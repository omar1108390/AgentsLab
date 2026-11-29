package com.dataonboard.web;

import com.dataonboard.config.AppProperties;
import com.dataonboard.model.AnalysisRun;
import com.dataonboard.service.RunResultService;
import io.swagger.v3.oas.annotations.Hidden;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;
import tools.jackson.databind.JsonNode;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Map;

/** Called only by the Celery workers. Protected by a shared token (X-Internal-Token). */
@Hidden
@RestController
@RequestMapping("/internal")
public class InternalController {

    private final RunResultService results;
    private final byte[] token;

    public InternalController(RunResultService results, AppProperties props) {
        this.results = results;
        this.token = props.internalToken().getBytes(StandardCharsets.UTF_8);
    }

    @PostMapping("/runs/{runId}/result")
    public Map<String, Object> result(@PathVariable Long runId,
                                      @RequestHeader(value = "X-Internal-Token", required = false) String given,
                                      @RequestBody JsonNode body) {
        if (given == null || !MessageDigest.isEqual(token, given.getBytes(StandardCharsets.UTF_8))) {
            throw new ApiException(HttpStatus.UNAUTHORIZED, "Invalid internal token");
        }
        AnalysisRun run = results.apply(runId, body);
        return Map.of("run_id", run.getId(), "status", run.getStatus().name());
    }
}
