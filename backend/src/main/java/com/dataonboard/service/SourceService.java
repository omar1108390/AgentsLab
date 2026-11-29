package com.dataonboard.service;

import com.dataonboard.config.AppProperties;
import com.dataonboard.model.DataSource;
import com.dataonboard.model.Enums.SourceFormat;
import com.dataonboard.model.Enums.SourceStatus;
import com.dataonboard.model.Enums.SourceType;
import com.dataonboard.repository.DataSourceRepository;
import com.dataonboard.web.ApiException;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.web.multipart.MultipartFile;
import tools.jackson.core.JacksonException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

import java.io.IOException;
import java.io.InputStream;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.List;
import java.util.Locale;

/** Registers data sources: file uploads and imports from external REST APIs. */
@Service
public class SourceService {

    private final DataSourceRepository sources;
    private final StorageService storage;
    private final ObjectMapper json;
    private final AppProperties props;
    private final HttpClient http;

    public SourceService(DataSourceRepository sources, StorageService storage, ObjectMapper json, AppProperties props) {
        this.sources = sources;
        this.storage = storage;
        this.json = json;
        this.props = props;
        this.http = HttpClient.newBuilder()
                .connectTimeout(Duration.ofSeconds(props.apiImportTimeoutSeconds()))
                .followRedirects(HttpClient.Redirect.NORMAL)
                .build();
    }

    public List<DataSource> list() {
        return sources.findAllByOrderByCreatedAtDesc();
    }

    public DataSource get(Long id) {
        return sources.findById(id).orElseThrow(() -> ApiException.notFound("Source", id));
    }

    public DataSource upload(MultipartFile file, String name) {
        if (file == null || file.isEmpty()) {
            throw ApiException.badRequest("The file is empty");
        }
        String fileName = safeFileName(file.getOriginalFilename());
        SourceFormat format = formatOf(fileName);
        byte[] data;
        try {
            data = file.getBytes();
        } catch (IOException e) {
            throw ApiException.badRequest("Cannot read the uploaded file");
        }
        if (fileName.toLowerCase(Locale.ROOT).endsWith(".json")) {  // (JSON Lines are checked by the agents)
            parseJsonRecords(data);  // reject invalid JSON now rather than in the agents
        }
        return store(name == null || name.isBlank() ? fileName : name.trim(), SourceType.FILE, null, fileName, format,
                data, file.getContentType());
    }

    public DataSource importFromApi(String name, String url) {
        URI uri;
        try {
            uri = URI.create(url.trim());
        } catch (IllegalArgumentException e) {
            throw ApiException.badRequest("Invalid URL: " + url);
        }
        byte[] data = fetch(uri);
        parseJsonRecords(data);
        String display = name == null || name.isBlank() ? uri.getHost() + uri.getPath() : name.trim();
        String fileName = slug(display) + ".json";
        return store(display, SourceType.API, uri.toString(), fileName, SourceFormat.JSON, data, "application/json");
    }

    // ------------------------------------------------------------------ helpers

    private DataSource store(String name, SourceType type, String url, String fileName, SourceFormat format,
                             byte[] data, String contentType) {
        DataSource s = new DataSource();
        s.setName(name);
        s.setSourceType(type);
        s.setOriginalUrl(url);
        s.setFileName(fileName);
        s.setFormat(format);
        s.setSizeBytes((long) data.length);
        s.setStatus(SourceStatus.UPLOADED);
        s = sources.save(s);  // the id is part of the object key
        String key = "sources/" + s.getId() + "/" + fileName;
        try {
            storage.put(key, data, contentType);
        } catch (RuntimeException e) {
            sources.delete(s);
            throw e;
        }
        s.setStoragePath(key);
        return sources.save(s);
    }

    private byte[] fetch(URI uri) {
        HttpRequest req = HttpRequest.newBuilder(uri)
                .timeout(Duration.ofSeconds(props.apiImportTimeoutSeconds()))
                .header("Accept", "application/json")
                .header("User-Agent", "DataOnboard-AI/1.0")
                .GET().build();
        try {
            HttpResponse<InputStream> resp = http.send(req, HttpResponse.BodyHandlers.ofInputStream());
            try (InputStream body = resp.body()) {
                if (resp.statusCode() >= 400) {
                    throw new ApiException(HttpStatus.BAD_GATEWAY,
                            "The API answered HTTP " + resp.statusCode() + " for " + uri);
                }
                byte[] data = body.readNBytes((int) props.maxUploadBytes() + 1);
                if (data.length > props.maxUploadBytes()) {
                    throw new ApiException(HttpStatus.CONTENT_TOO_LARGE, "The API response is larger than 50 MB");
                }
                return data;
            }
        } catch (IOException e) {
            throw new ApiException(HttpStatus.BAD_GATEWAY, "Cannot reach " + uri + ": " + e.getMessage());
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new ApiException(HttpStatus.SERVICE_UNAVAILABLE, "Import interrupted");
        }
    }

    /** Must be a JSON array of objects, or an object wrapping one (e.g. {"data": [...]}). */
    private void parseJsonRecords(byte[] data) {
        JsonNode root;
        try {
            root = json.readTree(data);
        } catch (JacksonException e) {
            throw ApiException.badRequest("The content is not valid JSON: " + e.getOriginalMessage());
        }
        boolean ok = (root.isArray() && !root.isEmpty())
                || (root.isObject() && !root.isEmpty());
        if (!ok) {
            throw ApiException.badRequest("JSON must be a non-empty list of records or an object");
        }
    }

    static SourceFormat formatOf(String fileName) {
        String lower = fileName.toLowerCase(Locale.ROOT);
        if (lower.endsWith(".csv") || lower.endsWith(".tsv") || lower.endsWith(".txt")) {
            return SourceFormat.CSV;
        }
        if (lower.endsWith(".json") || lower.endsWith(".jsonl") || lower.endsWith(".ndjson")) {
            return SourceFormat.JSON;
        }
        throw ApiException.badRequest("Unsupported file type: only CSV and JSON files are accepted");
    }

    static String safeFileName(String original) {
        String base = original == null ? "" : original.replace('\\', '/');
        base = base.substring(base.lastIndexOf('/') + 1);
        base = base.replaceAll("[^A-Za-z0-9._-]", "_");
        if (base.isBlank() || base.startsWith(".")) {
            throw ApiException.badRequest("Invalid file name");
        }
        return base.length() > 120 ? base.substring(base.length() - 120) : base;
    }

    static String slug(String s) {
        String slug = s.toLowerCase(Locale.ROOT).replaceAll("[^a-z0-9]+", "_").replaceAll("^_+|_+$", "");
        if (slug.isEmpty()) {
            slug = "api_source";
        }
        return slug.length() > 80 ? slug.substring(0, 80) : slug;
    }
}
