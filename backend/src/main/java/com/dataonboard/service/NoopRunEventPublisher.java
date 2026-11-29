package com.dataonboard.service;

import org.springframework.stereotype.Component;

/** Placeholder until the SSE layer exists. */
@Component
class NoopRunEventPublisher implements RunEventPublisher {

    @Override
    public void statusChanged(Long sourceId, Long runId, String event, String message) {
    }
}
