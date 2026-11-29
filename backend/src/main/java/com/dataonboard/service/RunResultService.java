package com.dataonboard.service;

import com.dataonboard.model.AgentResult;
import com.dataonboard.model.AnalysisRun;
import com.dataonboard.model.Artifact;
import com.dataonboard.model.DataSource;
import com.dataonboard.model.Enums.ArtifactType;
import com.dataonboard.model.Enums.RunStatus;
import com.dataonboard.model.Enums.SourceStatus;
import com.dataonboard.repository.AgentResultRepository;
import com.dataonboard.repository.AnalysisRunRepository;
import com.dataonboard.repository.ArtifactRepository;
import com.dataonboard.web.ApiException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import tools.jackson.databind.JsonNode;

import java.nio.charset.StandardCharsets;
import java.time.Instant;

/**
 * Applies the worker's final result (POST /internal/runs/{id}/result).
 * Idempotent: a retried callback replaces the previous agent results and artifacts of the same run.
 */
@Service
public class RunResultService {

    private final AnalysisRunRepository runs;
    private final AgentResultRepository agentResults;
    private final ArtifactRepository artifacts;
    private final StorageService storage;

    public RunResultService(AnalysisRunRepository runs, AgentResultRepository agentResults,
                            ArtifactRepository artifacts, StorageService storage) {
        this.runs = runs;
        this.agentResults = agentResults;
        this.artifacts = artifacts;
        this.storage = storage;
    }

    @Transactional
    public AnalysisRun apply(Long runId, JsonNode result) {
        AnalysisRun run = runs.findById(runId).orElseThrow(() -> ApiException.notFound("Run", runId));
        boolean done = "DONE".equals(text(result, "status"));

        run.setStatus(done ? RunStatus.DONE : RunStatus.FAILED);
        run.setFinishedAt(Instant.now());
        run.setCurrentAgent(null);
        if (run.getStartedAt() == null) {
            run.setStartedAt(run.getQueuedAt());
        }
        run.setAttempt(result.path("attempt").asInt(run.getAttempt()));
        run.setDurationMs(result.path("duration_ms").isNumber() ? result.path("duration_ms").asLong() : null);
        run.setLangfuseTraceId(text(result, "trace_id"));
        run.setTraceUrl(text(result, "trace_url"));
        JsonNode readiness = result.path("readiness");
        run.setReadinessScore(readiness.path("readiness_score").isNumber() ? readiness.path("readiness_score").asInt() : null);
        run.setReadinessStatus(text(readiness, "status"));
        JsonNode errors = result.path("errors");
        run.setErrorMessage(errors.isArray() && !errors.isEmpty()
                ? text(errors.get(errors.size() - 1), "agent") + ": " + text(errors.get(errors.size() - 1), "error")
                : null);

        // agent results (replace: idempotent)
        agentResults.deleteByRunId(runId);
        for (JsonNode a : result.path("agent_results")) {
            AgentResult r = new AgentResult();
            r.setRun(run);
            r.setAgentName(text(a, "agent_name"));
            r.setStatus(text(a, "status"));
            r.setDurationMs(a.path("duration_ms").isNumber() ? a.path("duration_ms").asLong() : null);
            r.setErrorMessage(text(a, "error"));
            JsonNode output = a.path("output");
            r.setOutput(output.isMissingNode() || output.isNull() ? null : output.toString());
            agentResults.save(r);
        }

        // artifacts: content goes to MinIO, metadata to PostgreSQL
        for (Artifact old : artifacts.findByRunIdOrderByIdAsc(runId)) {
            storage.delete(old.getStoragePath());
        }
        artifacts.deleteByRunId(runId);
        for (JsonNode a : result.path("artifacts")) {
            String fileName = text(a, "file_name");
            String content = a.path("content").asString("");
            if (fileName == null || fileName.contains("/") || fileName.contains("\\")) {
                continue;
            }
            byte[] data = content.getBytes(StandardCharsets.UTF_8);
            String key = "runs/" + runId + "/" + fileName;
            String contentType = text(a, "content_type");
            storage.put(key, data, contentType);
            Artifact art = new Artifact();
            art.setRun(run);
            art.setType(artifactType(text(a, "type")));
            art.setFileName(fileName);
            art.setStoragePath(key);
            art.setContentType(contentType);
            art.setSizeBytes((long) data.length);
            artifacts.save(art);
        }

        // the source moves on only if this is still its latest run
        DataSource source = run.getSource();
        boolean latest = runs.findFirstBySourceIdOrderByIdDesc(source.getId())
                .map(r -> r.getId().equals(runId)).orElse(false);
        if (latest) {
            source.setStatus(done ? SourceStatus.AWAITING_REVIEW : SourceStatus.FAILED);
        }
        return run;
    }

    private static ArtifactType artifactType(String type) {
        try {
            return type == null ? ArtifactType.OTHER : ArtifactType.valueOf(type);
        } catch (IllegalArgumentException e) {
            return ArtifactType.OTHER;
        }
    }

    static String text(JsonNode node, String field) {
        JsonNode v = node == null ? null : node.get(field);
        return v == null || v.isNull() ? null : v.asString();
    }
}
