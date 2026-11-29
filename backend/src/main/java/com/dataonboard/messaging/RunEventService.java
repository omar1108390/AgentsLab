package com.dataonboard.messaging;

import com.dataonboard.model.AnalysisRun;
import com.dataonboard.model.DataSource;
import com.dataonboard.model.Enums.RunStatus;
import com.dataonboard.model.Enums.SourceStatus;
import com.dataonboard.repository.AnalysisRunRepository;
import com.dataonboard.service.RunEventPublisher;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionTemplate;
import tools.jackson.core.JacksonException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;
import tools.jackson.databind.node.ObjectNode;

import java.time.Instant;
import java.util.EnumSet;
import java.util.Optional;

/**
 * Handles progress events from the workers (Redis Pub/Sub): updates the run / source status in the
 * database, then forwards the event to the browsers watching that source (SSE).
 */
@Service
public class RunEventService implements RunEventPublisher {

    private static final Logger log = LoggerFactory.getLogger(RunEventService.class);
    private static final EnumSet<RunStatus> ACTIVE = EnumSet.of(RunStatus.QUEUED, RunStatus.ANALYZING);

    private final AnalysisRunRepository runs;
    private final SseEmitterRegistry emitters;
    private final ObjectMapper json;
    private final TransactionTemplate tx;

    public RunEventService(AnalysisRunRepository runs, SseEmitterRegistry emitters, ObjectMapper json,
                           TransactionTemplate tx) {
        this.runs = runs;
        this.emitters = emitters;
        this.json = json;
        this.tx = tx;
    }

    /** Raw message from the Redis channel. Never throws: a bad message must not stop the listener. */
    public void onMessage(String raw) {
        JsonNode event;
        try {
            event = json.readTree(raw);
        } catch (JacksonException e) {
            log.warn("ignoring malformed event: {}", raw);
            return;
        }
        Long runId = asLong(event.get("run_id"));
        Long sourceId = asLong(event.get("source_id"));
        String type = event.path("event").asString("");
        if (runId == null || sourceId == null) {
            return;  // not one of ours (e.g. a CLI or test run)
        }
        try {
            Optional<Long> owner = tx.execute(status -> apply(runId, type, event));
            if (owner == null || owner.isEmpty() || !owner.get().equals(sourceId)) {
                return;  // unknown run, or source id mismatch
            }
        } catch (RuntimeException e) {
            log.error("could not apply event {} for run {}: {}", type, runId, e.getMessage());
        }
        emitters.send(sourceId, type, event.toString(), runId + ":" + type);
    }

    /** Returns the run's source id when the run exists. */
    private Optional<Long> apply(Long runId, String type, JsonNode event) {
        Optional<AnalysisRun> found = runs.findById(runId);
        if (found.isEmpty()) {
            return Optional.empty();
        }
        AnalysisRun run = found.get();
        DataSource source = run.getSource();
        boolean latest = runs.findFirstBySourceIdOrderByIdDesc(source.getId())
                .map(r -> r.getId().equals(runId)).orElse(false);
        switch (type) {
            case "RUN_STARTED" -> {
                if (ACTIVE.contains(run.getStatus())) {
                    run.setStatus(RunStatus.ANALYZING);
                    run.setAttempt(event.path("attempt").asInt(run.getAttempt()));
                    if (run.getStartedAt() == null) {
                        run.setStartedAt(Instant.now());
                    }
                    if (latest) {
                        source.setStatus(SourceStatus.ANALYZING);
                    }
                }
            }
            case "AGENT_STARTED" -> {
                if (ACTIVE.contains(run.getStatus())) {
                    run.setCurrentAgent(event.path("agent").asString(null));
                }
            }
            case "RUN_RETRYING" -> {
                if (ACTIVE.contains(run.getStatus())) {
                    run.setStatus(RunStatus.QUEUED);
                    run.setCurrentAgent(null);
                    run.setErrorMessage(event.path("error").asString(null));
                    if (latest) {
                        source.setStatus(SourceStatus.QUEUED);
                    }
                }
            }
            case "RUN_FAILED" -> {
                // normally already set by the result callback; this covers an undelivered callback
                if (ACTIVE.contains(run.getStatus())) {
                    run.setStatus(RunStatus.FAILED);
                    run.setFinishedAt(Instant.now());
                    run.setErrorMessage(event.path("error").asString(null));
                    if (latest) {
                        source.setStatus(SourceStatus.FAILED);
                    }
                }
            }
            default -> {
                // RUN_QUEUED, AGENT_FINISHED, AGENT_FAILED, RUN_COMPLETED: forwarded only
            }
        }
        return Optional.of(source.getId());
    }

    /** Backend-originated events (review decision, enqueue failure). */
    @Override
    public void statusChanged(Long sourceId, Long runId, String event, String message) {
        ObjectNode node = json.createObjectNode();
        node.put("source_id", sourceId);
        if (runId != null) {
            node.put("run_id", runId);
        }
        node.put("event", event);
        if (message != null) {
            node.put("message", message);
        }
        node.put("timestamp", Instant.now().toString());
        emitters.send(sourceId, event, node.toString(), null);
    }

    private static Long asLong(JsonNode n) {
        if (n == null || n.isNull()) {
            return null;
        }
        if (n.isNumber()) {
            return n.asLong();
        }
        try {
            return Long.parseLong(n.asString());
        } catch (NumberFormatException e) {
            return null;
        }
    }
}
