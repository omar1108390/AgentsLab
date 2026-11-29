package com.dataonboard.model;

import com.dataonboard.model.Enums.ReviewDecision;
import jakarta.persistence.*;

import java.time.Instant;

@Entity
@Table(name = "review", indexes = @Index(name = "idx_review_source", columnList = "source_id"))
public class Review {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "source_id")
    private DataSource source;

    /** The run whose result was reviewed. */
    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "run_id")
    private AnalysisRun run;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 10)
    private ReviewDecision decision;

    @Column(length = 2000)
    private String comment;

    @Column(nullable = false)
    private Instant reviewedAt = Instant.now();

    public Long getId() { return id; }
    public DataSource getSource() { return source; }
    public void setSource(DataSource source) { this.source = source; }
    public AnalysisRun getRun() { return run; }
    public void setRun(AnalysisRun run) { this.run = run; }
    public ReviewDecision getDecision() { return decision; }
    public void setDecision(ReviewDecision decision) { this.decision = decision; }
    public String getComment() { return comment; }
    public void setComment(String comment) { this.comment = comment; }
    public Instant getReviewedAt() { return reviewedAt; }
}
