package com.dataonboard.messaging;

import com.dataonboard.config.AppProperties;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

import java.io.IOException;
import java.time.Duration;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.CopyOnWriteArraySet;

/** Open SSE connections, grouped by data source id. */
@Component
public class SseEmitterRegistry {

    private static final Logger log = LoggerFactory.getLogger(SseEmitterRegistry.class);

    private final Map<Long, Set<SseEmitter>> bySource = new ConcurrentHashMap<>();
    private final long timeoutMs;

    public SseEmitterRegistry(AppProperties props) {
        this.timeoutMs = Duration.ofMinutes(props.sseTimeoutMinutes() > 0 ? props.sseTimeoutMinutes() : 30).toMillis();
    }

    public SseEmitter register(Long sourceId) {
        SseEmitter emitter = new SseEmitter(timeoutMs);
        Set<SseEmitter> set = bySource.computeIfAbsent(sourceId, k -> new CopyOnWriteArraySet<>());
        set.add(emitter);
        Runnable remove = () -> {
            set.remove(emitter);
            bySource.computeIfPresent(sourceId, (k, v) -> v.isEmpty() ? null : v);
        };
        emitter.onCompletion(remove);
        emitter.onTimeout(() -> {
            remove.run();
            emitter.complete();
        });
        emitter.onError(e -> remove.run());
        return emitter;
    }

    /** Send one named event (data is a JSON string) to every client watching the source. */
    public void send(Long sourceId, String eventName, String jsonData, String id) {
        Set<SseEmitter> set = bySource.get(sourceId);
        if (set == null) {
            return;
        }
        for (SseEmitter emitter : set) {
            sendTo(emitter, eventName, jsonData, id);
        }
    }

    public boolean sendTo(SseEmitter emitter, String eventName, String jsonData, String id) {
        try {
            SseEmitter.SseEventBuilder event = SseEmitter.event().name(eventName).data(jsonData);
            if (id != null) {
                event.id(id);
            }
            emitter.send(event);
            return true;
        } catch (IOException | IllegalStateException e) {
            // client went away: Spring calls onError/onCompletion, which removes it
            log.debug("SSE send failed: {}", e.getMessage());
            emitter.completeWithError(e);
            return false;
        }
    }

    /** Comment line every 15 s: keeps proxies from closing idle streams and detects dead clients. */
    @Scheduled(fixedRate = 15000)
    public void heartbeat() {
        bySource.values().forEach(set -> set.forEach(emitter -> {
            try {
                emitter.send(SseEmitter.event().comment("ping"));
            } catch (IOException | IllegalStateException e) {
                emitter.completeWithError(e);
            }
        }));
    }

    public int connections(Long sourceId) {
        Set<SseEmitter> set = bySource.get(sourceId);
        return set == null ? 0 : set.size();
    }
}
