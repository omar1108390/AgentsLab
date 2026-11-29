package com.dataonboard.web;

import com.dataonboard.model.DataSource;
import com.dataonboard.repository.AnalysisRunRepository;
import com.dataonboard.service.SourceService;
import com.dataonboard.web.dto.Dtos.ImportFromApiRequest;
import com.dataonboard.web.dto.Dtos.SourceDto;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;

import java.util.List;

@RestController
@RequestMapping("/api/sources")
@Tag(name = "Sources", description = "Register and list data sources")
public class SourceController {

    private final SourceService sources;
    private final AnalysisRunRepository runs;

    public SourceController(SourceService sources, AnalysisRunRepository runs) {
        this.sources = sources;
        this.runs = runs;
    }

    @PostMapping(value = "/upload", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    @ResponseStatus(HttpStatus.CREATED)
    @Operation(summary = "Upload a CSV or JSON file (max 50 MB)")
    public SourceDto upload(@RequestPart("file") MultipartFile file,
                            @RequestParam(value = "name", required = false) String name) {
        return dto(sources.upload(file, name));
    }

    @PostMapping("/from-api")
    @ResponseStatus(HttpStatus.CREATED)
    @Operation(summary = "Register a source from an external REST API URL returning JSON")
    public SourceDto fromApi(@Valid @RequestBody ImportFromApiRequest req) {
        return dto(sources.importFromApi(req.name(), req.url()));
    }

    @GetMapping
    @Operation(summary = "List all data sources, newest first")
    public List<SourceDto> list() {
        return sources.list().stream().map(this::dto).toList();
    }

    @GetMapping("/{id}")
    @Operation(summary = "Get one data source with its status and latest run")
    public SourceDto get(@PathVariable Long id) {
        return dto(sources.get(id));
    }

    private SourceDto dto(DataSource s) {
        return SourceDto.of(s, runs.findFirstBySourceIdOrderByIdDesc(s.getId()).orElse(null));
    }
}
