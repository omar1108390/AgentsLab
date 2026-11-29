package com.dataonboard.web;

import com.dataonboard.model.Artifact;
import com.dataonboard.service.ReportService;
import com.dataonboard.service.StorageService;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import org.springframework.core.io.InputStreamResource;
import org.springframework.http.ContentDisposition;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/artifacts")
@Tag(name = "Artifacts", description = "Download generated files")
public class ArtifactController {

    private final ReportService reports;
    private final StorageService storage;

    public ArtifactController(ReportService reports, StorageService storage) {
        this.reports = reports;
        this.storage = storage;
    }

    @GetMapping("/{id}/download")
    @Operation(summary = "Download one artifact (SQL, JSON config, Markdown docs)")
    public ResponseEntity<InputStreamResource> download(@PathVariable Long id) {
        Artifact a = reports.artifact(id);
        MediaType type = a.getContentType() == null ? MediaType.APPLICATION_OCTET_STREAM
                : MediaType.parseMediaType(a.getContentType());
        ResponseEntity.BodyBuilder response = ResponseEntity.ok()
                .contentType(type)
                .header(HttpHeaders.CONTENT_DISPOSITION,
                        ContentDisposition.attachment().filename(a.getFileName()).build().toString());
        if (a.getSizeBytes() != null) {
            response.contentLength(a.getSizeBytes());
        }
        return response.body(new InputStreamResource(storage.get(a.getStoragePath())));
    }
}
