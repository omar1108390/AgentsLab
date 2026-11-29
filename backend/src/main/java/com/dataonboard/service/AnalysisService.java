package com.dataonboard.service;

import com.dataonboard.model.AnalysisRun;
import com.dataonboard.model.DataSource;
import com.dataonboard.model.Enums.ReviewDecision;
import com.dataonboard.model.Enums.RunStatus;
import com.dataonboard.model.Enums.SourceStatus;
import com.dataonboard.model.Review;
import com.dataonboard.repository.AnalysisRunRepository;
import com.dataonboard.repository.DataSourceRepository;
import com.dataonboard.repository.ReviewRepository;
import com.dataonboard.web.ApiException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.Instant;
import java.util.EnumSet;
import java.util.Set;

/** Queues analyses and records review decisions (the state machine of section 9.2). */
@Service
public class AnalysisService {

    /** States from which "Analyze" is allowed. */
    private static final Set<SourceStatus> CAN_ANALYZE =
            EnumSet.of(SourceStatus.UPLOADED, SourceStatus.FAILED, SourceStatus.REJECTED, SourceStatus.AWAITING_REVIEW);

    private final DataSourceRepository sources;
    private final AnalysisRunRepository runs;
    private final ReviewRepository reviews;
    private final AgentClient agents;
    private final StorageService storage;
    private final RunEventPublisher events;

    public AnalysisService(DataSourceRepository sources, AnalysisRunRepository runs, ReviewRepository reviews,
                           AgentClient agents, StorageService storage, RunEventPublisher events) {
        this.sources = sources;
        this.runs = runs;
        this.reviews = reviews;
        this.agents = agents;
        this.storage = storage;
        this.events = events;
    }

    /**
     * Create the run, then enqueue it. Not one transaction on purpose: the run row must be committed
     * before the worker can report progress on it.
     */
    public AnalysisRun analyze(Long sourceId) {
        DataSource source = sources.findById(sourceId).orElseThrow(() -> ApiException.notFound("Source", sourceId));
        if (!CAN_ANALYZE.contains(source.getStatus())) {
            throw ApiException.conflict("Source " + sourceId + " is " + source.getStatus() + ": it cannot be analyzed now");
        }
        AnalysisRun run = new AnalysisRun();
        run.setSource(source);
        run.setStatus(RunStatus.QUEUED);
        run.setQueuedAt(Instant.now());
        run = runs.save(run);
        source.setStatus(SourceStatus.QUEUED);
        sources.save(source);

        try {
            AgentClient.RunAccepted accepted = agents.enqueue(new AgentClient.RunRequest(
                    run.getId().toString(), sourceId.toString(), storage.uri(source.getStoragePath()),
                    source.getFileName(), source.getSourceType().name()));
            run.setCeleryTaskId(accepted.celeryTaskId());
            return runs.save(run);
        } catch (ApiException e) {
            run.setStatus(RunStatus.FAILED);
            run.setErrorMessage(e.getMessage());
            run.setFinishedAt(Instant.now());
            runs.save(run);
            source.setStatus(SourceStatus.FAILED);
            sources.save(source);
            events.statusChanged(sourceId, run.getId(), "RUN_FAILED", e.getMessage());
            throw e;
        }
    }

    @Transactional
    public Review review(Long sourceId, ReviewDecision decision, String comment) {
        DataSource source = sources.findById(sourceId).orElseThrow(() -> ApiException.notFound("Source", sourceId));
        if (source.getStatus() != SourceStatus.AWAITING_REVIEW) {
            throw ApiException.conflict("Source " + sourceId + " is " + source.getStatus()
                    + ": only a source AWAITING_REVIEW can be approved or rejected");
        }
        Review review = new Review();
        review.setSource(source);
        review.setRun(runs.findFirstBySourceIdAndStatusOrderByIdDesc(sourceId, RunStatus.DONE).orElse(null));
        review.setDecision(decision);
        review.setComment(comment);
        source.setStatus(decision == ReviewDecision.APPROVED ? SourceStatus.APPROVED : SourceStatus.REJECTED);
        Review saved = reviews.save(review);
        events.statusChanged(sourceId, review.getRun() == null ? null : review.getRun().getId(),
                "REVIEW_" + decision.name(), comment);
        return saved;
    }
}
