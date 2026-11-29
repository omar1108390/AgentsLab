package com.dataonboard.service;

import com.dataonboard.model.AgentResult;
import com.dataonboard.model.AnalysisRun;
import com.dataonboard.model.Artifact;
import com.dataonboard.model.DataSource;
import com.dataonboard.model.Enums.RunStatus;
import com.dataonboard.repository.*;
import com.dataonboard.web.ApiException;
import com.dataonboard.web.dto.Dtos.*;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

import java.util.List;
import java.util.Map;
import java.util.function.Function;
import java.util.stream.Collectors;

/** Read side: report, artifacts, run history, current status. */
@Service
@Transactional(readOnly = true)
public class ReportService {

    private final DataSourceRepository sources;
    private final AnalysisRunRepository runs;
    private final AgentResultRepository agentResults;
    private final ArtifactRepository artifacts;
    private final ReviewRepository reviews;
    private final ObjectMapper json;

    public ReportService(DataSourceRepository sources, AnalysisRunRepository runs, AgentResultRepository agentResults,
                         ArtifactRepository artifacts, ReviewRepository reviews, ObjectMapper json) {
        this.sources = sources;
        this.runs = runs;
        this.agentResults = agentResults;
        this.artifacts = artifacts;
        this.reviews = reviews;
        this.json = json;
    }

    private DataSource source(Long id) {
        return sources.findById(id).orElseThrow(() -> ApiException.notFound("Source", id));
    }

    /** Report of the latest successful run. */
    public ReportDto report(Long sourceId) {
        DataSource source = source(sourceId);
        AnalysisRun run = runs.findFirstBySourceIdAndStatusOrderByIdDesc(sourceId, RunStatus.DONE)
                .orElseThrow(() -> ApiException.notFound("Completed analysis for source", sourceId));
        List<AgentResult> results = agentResults.findByRunIdOrderByIdAsc(run.getId());
        Map<String, AgentResult> byAgent = results.stream()
                .collect(Collectors.toMap(AgentResult::getAgentName, Function.identity(), (a, b) -> b));
        List<AgentStepDto> steps = results.stream()
                .map(r -> new AgentStepDto(r.getAgentName(), r.getStatus(), r.getDurationMs(), r.getErrorMessage()))
                .toList();
        ReviewDto lastReview = reviews.findBySourceIdOrderByReviewedAtDesc(sourceId).stream()
                .findFirst().map(ReviewDto::of).orElse(null);
        return new ReportDto(
                SourceDto.of(source, runs.findFirstBySourceIdOrderByIdDesc(sourceId).orElse(run)),
                RunDto.of(run),
                output(byAgent.get("schema")),
                output(byAgent.get("quality")),
                output(byAgent.get("readiness")),
                steps,
                artifacts.findByRunIdOrderByIdAsc(run.getId()).stream().map(ArtifactDto::of).toList(),
                lastReview);
    }

    /** Artifacts of the latest successful run. */
    public List<ArtifactDto> artifacts(Long sourceId) {
        source(sourceId);
        return runs.findFirstBySourceIdAndStatusOrderByIdDesc(sourceId, RunStatus.DONE)
                .map(run -> artifacts.findByRunIdOrderByIdAsc(run.getId()).stream().map(ArtifactDto::of).toList())
                .orElse(List.of());
    }

    public Artifact artifact(Long artifactId) {
        return artifacts.findById(artifactId).orElseThrow(() -> ApiException.notFound("Artifact", artifactId));
    }

    public List<RunDto> runs(Long sourceId) {
        source(sourceId);
        return runs.findBySourceIdOrderByIdDesc(sourceId).stream().map(RunDto::of).toList();
    }

    public List<ReviewDto> reviews(Long sourceId) {
        source(sourceId);
        return reviews.findBySourceIdOrderByReviewedAtDesc(sourceId).stream().map(ReviewDto::of).toList();
    }

    public StatusDto status(Long sourceId) {
        DataSource source = source(sourceId);
        AnalysisRun run = runs.findFirstBySourceIdOrderByIdDesc(sourceId).orElse(null);
        if (run == null) {
            return new StatusDto(sourceId, source.getStatus(), null, null, null, 0, 4, null, null, null);
        }
        int step = switch (run.getStatus()) {
            case DONE -> 4;
            case QUEUED -> 0;
            default -> stepOf(run.getCurrentAgent());
        };
        return new StatusDto(sourceId, source.getStatus(), run.getId(), run.getStatus(), run.getCurrentAgent(), step, 4,
                run.getReadinessScore(), run.getTraceUrl(), run.getErrorMessage());
    }

    static int stepOf(String agent) {
        if (agent == null) {
            return 0;
        }
        return switch (agent) {
            case "schema" -> 1;
            case "quality" -> 2;
            case "readiness" -> 3;
            case "preparation" -> 4;
            default -> 0;
        };
    }

    private JsonNode output(AgentResult r) {
        return r == null || r.getOutput() == null ? null : json.readTree(r.getOutput());
    }
}
