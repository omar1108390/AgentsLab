package com.dataonboard.web;

import com.dataonboard.messaging.SseEmitterRegistry;
import com.dataonboard.service.ReportService;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import org.springframework.http.MediaType;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;
import tools.jackson.databind.ObjectMapper;

@RestController
@Tag(name = "Live events", description = "Server-Sent Events stream of analysis progress")
public class EventsController {

    private final SseEmitterRegistry emitters;
    private final ReportService reports;
    private final ObjectMapper json;

    public EventsController(SseEmitterRegistry emitters, ReportService reports, ObjectMapper json) {
        this.emitters = emitters;
        this.reports = reports;
        this.json = json;
    }

    @GetMapping(value = "/api/sources/{id}/events", produces = MediaType.TEXT_EVENT_STREAM_VALUE)
    @Operation(summary = "SSE stream: first a 'status' event with the current state, then every progress event "
            + "(RUN_STARTED, AGENT_STARTED, AGENT_FINISHED, RUN_COMPLETED, ...)")
    public SseEmitter events(@PathVariable Long id) {
        String status = json.writeValueAsString(reports.status(id));  // 404 if the source does not exist
        SseEmitter emitter = emitters.register(id);
        emitters.sendTo(emitter, "status", status, null);
        return emitter;
    }
}
