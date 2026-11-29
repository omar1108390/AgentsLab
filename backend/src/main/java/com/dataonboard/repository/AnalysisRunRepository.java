package com.dataonboard.repository;

import com.dataonboard.model.AnalysisRun;
import com.dataonboard.model.Enums.RunStatus;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;
import java.util.Optional;

public interface AnalysisRunRepository extends JpaRepository<AnalysisRun, Long> {
    List<AnalysisRun> findBySourceIdOrderByIdDesc(Long sourceId);

    Optional<AnalysisRun> findFirstBySourceIdOrderByIdDesc(Long sourceId);

    Optional<AnalysisRun> findFirstBySourceIdAndStatusOrderByIdDesc(Long sourceId, RunStatus status);

    long countBySourceId(Long sourceId);
}
