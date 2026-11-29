package com.dataonboard.web.dto;

import com.dataonboard.model.AnalysisRun;
import com.dataonboard.model.Artifact;
import com.dataonboard.model.DataSource;
import com.dataonboard.model.Enums.*;
import com.dataonboard.model.Review;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import tools.jackson.databind.JsonNode;

import java.time.Instant;
import java.util.List;

/** Request and response bodies of the REST API. */
public final class Dtos {

    private Dtos() {
    }

    // ------------------------------------------------------------------ requests

    public record ImportFromApiRequest(
            @Size(max = 200) String name,
            @NotBlank @Size(max = 2048) @Pattern(regexp = "(?i)^https?://.+", message = "must be an http(s) URL") String url) {
    }

    public record ReviewRequest(@NotNull ReviewDecision decision, @Size(max = 2000) String comment) {
    }

    // ------------------------------------------------------------------ responses

    public record SourceDto(Long id, String name, SourceType sourceType, String originalUrl, String fileName,
                            SourceFormat format, Long sizeBytes, SourceStatus status, Instant createdAt,
                            Instant updatedAt, RunDto latestRun) {
        public static SourceDto of(DataSource s, AnalysisRun latest) {
            return new SourceDto(s.getId(), s.getName(), s.getSourceType(), s.getOriginalUrl(), s.getFileName(),
                    s.getFormat(), s.getSizeBytes(), s.getStatus(), s.getCreatedAt(), s.getUpdatedAt(),
                    latest == null ? null : RunDto.of(latest));
        }
    }

    public record RunDto(Long id, RunStatus status, int attempt, String currentAgent, Integer readinessScore,
                         String readinessStatus, String traceId, String traceUrl, String errorMessage,
                         Instant queuedAt, Instant startedAt, Instant finishedAt, Long durationMs) {
        public static RunDto of(AnalysisRun r) {
            return new RunDto(r.getId(), r.getStatus(), r.getAttempt(), r.getCurrentAgent(), r.getReadinessScore(),
                    r.getReadinessStatus(), r.getLangfuseTraceId(), r.getTraceUrl(), r.getErrorMessage(),
                    r.getQueuedAt(), r.getStartedAt(), r.getFinishedAt(), r.getDurationMs());
        }
    }

    public record AnalyzeResponse(Long runId, Long sourceId, RunStatus status) {
    }

    public record ArtifactDto(Long id, Long runId, ArtifactType type, String fileName, String contentType,
                              Long sizeBytes, String downloadUrl) {
        public static ArtifactDto of(Artifact a) {
            return new ArtifactDto(a.getId(), a.getRun().getId(), a.getType(), a.getFileName(), a.getContentType(),
                    a.getSizeBytes(), "/api/artifacts/" + a.getId() + "/download");
        }
    }

    public record AgentStepDto(String agent, String status, Long durationMs, String error) {
    }

    public record ReportDto(SourceDto source, RunDto run, JsonNode schema, JsonNode quality, JsonNode readiness,
                            List<AgentStepDto> agents, List<ArtifactDto> artifacts, ReviewDto lastReview) {
    }

    public record ReviewDto(Long id, Long sourceId, Long runId, ReviewDecision decision, String comment,
                            Instant reviewedAt) {
        public static ReviewDto of(Review r) {
            return new ReviewDto(r.getId(), r.getSource().getId(), r.getRun() == null ? null : r.getRun().getId(),
                    r.getDecision(), r.getComment(), r.getReviewedAt());
        }
    }

    /** Current state, sent first on every SSE (re)connection and by GET /status. */
    public record StatusDto(Long sourceId, SourceStatus sourceStatus, Long runId, RunStatus runStatus,
                            String currentAgent, Integer step, Integer totalSteps, Integer readinessScore,
                            String traceUrl, String errorMessage) {
    }
}
