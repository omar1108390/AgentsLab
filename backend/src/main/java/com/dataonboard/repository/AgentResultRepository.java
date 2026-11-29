package com.dataonboard.repository;

import com.dataonboard.model.AgentResult;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;

public interface AgentResultRepository extends JpaRepository<AgentResult, Long> {
    List<AgentResult> findByRunIdOrderByIdAsc(Long runId);

    void deleteByRunId(Long runId);
}
