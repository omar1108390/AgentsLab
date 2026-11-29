package com.dataonboard.model;

import com.dataonboard.model.Enums.RunStatus;
import jakarta.persistence.*;

import java.time.Instant;

@Entity
@Table(name = "analysis_run", indexes = @Index(name = "idx_run_source", columnList = "source_id"))
public class AnalysisRun {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "source_id")
    private DataSource source;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 20)
    private RunStatus status;

    private String celeryTaskId;
    private String langfuseTraceId;

    @Column(length = 1024)
    private String traceUrl;

    /** Worker attempt that produced the result (1 = first try, 2+ = retried). */
    private int attempt = 1;

    private Integer readinessScore;
    private String readinessStatus;
    private String currentAgent;
    private Long durationMs;

    @Column(length = 4000)
    private String errorMessage;

    @Column(nullable = false)
    private Instant queuedAt;
    private Instant startedAt;
    private Instant finishedAt;

    public Long getId() { return id; }
    public DataSource getSource() { return source; }
    public void setSource(DataSource source) { this.source = source; }
    public RunStatus getStatus() { return status; }
    public void setStatus(RunStatus status) { this.status = status; }
    public String getCeleryTaskId() { return celeryTaskId; }
    public void setCeleryTaskId(String celeryTaskId) { this.celeryTaskId = celeryTaskId; }
    public String getLangfuseTraceId() { return langfuseTraceId; }
    public void setLangfuseTraceId(String langfuseTraceId) { this.langfuseTraceId = langfuseTraceId; }
    public String getTraceUrl() { return traceUrl; }
    public void setTraceUrl(String traceUrl) { this.traceUrl = traceUrl; }
    public int getAttempt() { return attempt; }
    public void setAttempt(int attempt) { this.attempt = attempt; }
    public Integer getReadinessScore() { return readinessScore; }
    public void setReadinessScore(Integer readinessScore) { this.readinessScore = readinessScore; }
    public String getReadinessStatus() { return readinessStatus; }
    public void setReadinessStatus(String readinessStatus) { this.readinessStatus = readinessStatus; }
    public String getCurrentAgent() { return currentAgent; }
    public void setCurrentAgent(String currentAgent) { this.currentAgent = currentAgent; }
    public Long getDurationMs() { return durationMs; }
    public void setDurationMs(Long durationMs) { this.durationMs = durationMs; }
    public String getErrorMessage() { return errorMessage; }
    public void setErrorMessage(String errorMessage) {
        this.errorMessage = errorMessage == null || errorMessage.length() <= 4000 ? errorMessage : errorMessage.substring(0, 4000);
    }
    public Instant getQueuedAt() { return queuedAt; }
    public void setQueuedAt(Instant queuedAt) { this.queuedAt = queuedAt; }
    public Instant getStartedAt() { return startedAt; }
    public void setStartedAt(Instant startedAt) { this.startedAt = startedAt; }
    public Instant getFinishedAt() { return finishedAt; }
    public void setFinishedAt(Instant finishedAt) { this.finishedAt = finishedAt; }
}
