package com.dataonboard.repository;

import com.dataonboard.model.Artifact;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;

public interface ArtifactRepository extends JpaRepository<Artifact, Long> {
    List<Artifact> findByRunIdOrderByIdAsc(Long runId);

    void deleteByRunId(Long runId);
}
