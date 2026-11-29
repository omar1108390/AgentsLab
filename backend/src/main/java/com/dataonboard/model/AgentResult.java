package com.dataonboard.model;

import jakarta.persistence.*;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;

@Entity
@Table(name = "agent_result", indexes = @Index(name = "idx_agent_result_run", columnList = "run_id"))
public class AgentResult {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "run_id")
    private AnalysisRun run;

    @Column(nullable = false, length = 40)
    private String agentName;

    /** Agent output as JSON text (jsonb on PostgreSQL). */
    @JdbcTypeCode(SqlTypes.JSON)
    private String output;

    @Column(length = 20)
    private String status;

    private Long durationMs;

    @Column(length = 4000)
    private String errorMessage;

    public Long getId() { return id; }
    public AnalysisRun getRun() { return run; }
    public void setRun(AnalysisRun run) { this.run = run; }
    public String getAgentName() { return agentName; }
    public void setAgentName(String agentName) { this.agentName = agentName; }
    public String getOutput() { return output; }
    public void setOutput(String output) { this.output = output; }
    public String getStatus() { return status; }
    public void setStatus(String status) { this.status = status; }
    public Long getDurationMs() { return durationMs; }
    public void setDurationMs(Long durationMs) { this.durationMs = durationMs; }
    public String getErrorMessage() { return errorMessage; }
    public void setErrorMessage(String errorMessage) {
        this.errorMessage = errorMessage == null || errorMessage.length() <= 4000 ? errorMessage : errorMessage.substring(0, 4000);
    }
}
