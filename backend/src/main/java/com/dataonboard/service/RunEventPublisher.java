package com.dataonboard.service;

/**
 * Pushes backend-originated events (review decisions, enqueue failures) to the live SSE streams.
 * Implemented by the messaging layer; a no-op implementation is used when it is absent.
 */
public interface RunEventPublisher {

    void statusChanged(Long sourceId, Long runId, String event, String message);
}
