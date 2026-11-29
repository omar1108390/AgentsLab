package com.dataonboard.model;

import com.dataonboard.model.Enums.ArtifactType;
import jakarta.persistence.*;

import java.time.Instant;

@Entity
@Table(name = "artifact", indexes = @Index(name = "idx_artifact_run", columnList = "run_id"))
public class Artifact {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "run_id")
    private AnalysisRun run;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 20)
    private ArtifactType type;

    @Column(nullable = false)
    private String fileName;

    /** Object key in the MinIO bucket. */
    @Column(nullable = false)
    private String storagePath;

    private String contentType;
    private Long sizeBytes;

    @Column(nullable = false)
    private Instant createdAt = Instant.now();

    public Long getId() { return id; }
    public AnalysisRun getRun() { return run; }
    public void setRun(AnalysisRun run) { this.run = run; }
    public ArtifactType getType() { return type; }
    public void setType(ArtifactType type) { this.type = type; }
    public String getFileName() { return fileName; }
    public void setFileName(String fileName) { this.fileName = fileName; }
    public String getStoragePath() { return storagePath; }
    public void setStoragePath(String storagePath) { this.storagePath = storagePath; }
    public String getContentType() { return contentType; }
    public void setContentType(String contentType) { this.contentType = contentType; }
    public Long getSizeBytes() { return sizeBytes; }
    public void setSizeBytes(Long sizeBytes) { this.sizeBytes = sizeBytes; }
    public Instant getCreatedAt() { return createdAt; }
}
