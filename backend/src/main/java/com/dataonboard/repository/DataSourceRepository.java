package com.dataonboard.repository;

import com.dataonboard.model.DataSource;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;

public interface DataSourceRepository extends JpaRepository<DataSource, Long> {
    List<DataSource> findAllByOrderByCreatedAtDesc();
}
