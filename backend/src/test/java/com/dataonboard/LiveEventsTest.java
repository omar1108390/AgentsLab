package com.dataonboard;

import com.dataonboard.messaging.RunEventService;
import com.dataonboard.messaging.SseEmitterRegistry;
import com.dataonboard.service.AgentClient;
import com.dataonboard.service.StorageService;
import com.jayway.jsonpath.JsonPath;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;

import static org.assertj.core.api.Assertions.assertThat;
import static org.hamcrest.Matchers.containsString;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.doAnswer;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

/** Worker events -> database status + SSE stream. */
@SpringBootTest
@ActiveProfiles("test")
@AutoConfigureMockMvc
class LiveEventsTest {

    @Autowired
    MockMvc mvc;

    @Autowired
    RunEventService events;

    @Autowired
    SseEmitterRegistry emitters;

    @MockitoBean
    StorageService storage;

    @MockitoBean
    AgentClient agents;

    @Test
    void workerEventsUpdateStatusAndReachTheStream() throws Exception {
        when(storage.uri(anyString())).thenAnswer(i -> "s3://b/" + i.getArgument(0));
        doAnswer(i -> new AgentClient.RunAccepted(((AgentClient.RunRequest) i.getArgument(0)).runId(), "t", "QUEUED"))
                .when(agents).enqueue(any());
        String src = mvc.perform(multipart("/api/sources/upload")
                        .file(new MockMultipartFile("file", "e.csv", "text/csv", "a\n1\n".getBytes())))
                .andReturn().getResponse().getContentAsString();
        long sourceId = ((Number) JsonPath.read(src, "$.id")).longValue();
        String run = mvc.perform(post("/api/sources/" + sourceId + "/analyze")).andReturn().getResponse().getContentAsString();
        long runId = ((Number) JsonPath.read(run, "$.runId")).longValue();

        // open the SSE stream: the first event is the current status
        MvcResult stream = mvc.perform(get("/api/sources/" + sourceId + "/events"))
                .andExpect(request().asyncStarted()).andReturn();
        assertThat(emitters.connections(sourceId)).isEqualTo(1);

        String base = "{\"run_id\":\"" + runId + "\",\"source_id\":\"" + sourceId + "\",";
        events.onMessage(base + "\"event\":\"RUN_STARTED\",\"attempt\":1}");
        events.onMessage(base + "\"event\":\"AGENT_STARTED\",\"agent\":\"quality\",\"step\":2}");
        mvc.perform(get("/api/sources/" + sourceId + "/status"))
                .andExpect(jsonPath("$.sourceStatus").value("ANALYZING"))
                .andExpect(jsonPath("$.runStatus").value("ANALYZING"))
                .andExpect(jsonPath("$.currentAgent").value("quality"))
                .andExpect(jsonPath("$.step").value(2));

        // temporary error: back to the queue
        events.onMessage(base + "\"event\":\"RUN_RETRYING\",\"error\":\"MCP down\"}");
        mvc.perform(get("/api/sources/" + sourceId)).andExpect(jsonPath("$.status").value("QUEUED"));

        // RUN_FAILED without a callback (undelivered) still ends the run
        events.onMessage(base + "\"event\":\"RUN_FAILED\",\"error\":\"gave up\"}");
        mvc.perform(get("/api/sources/" + sourceId)).andExpect(jsonPath("$.status").value("FAILED"))
                .andExpect(jsonPath("$.latestRun.errorMessage").value("gave up"));

        // garbage and foreign runs are ignored
        events.onMessage("not json");
        events.onMessage("{\"run_id\":\"cli-123\",\"source_id\":\"cli\",\"event\":\"RUN_STARTED\"}");
        events.onMessage("{\"run_id\":\"999999\",\"source_id\":\"" + sourceId + "\",\"event\":\"RUN_STARTED\"}");

        String body = stream.getResponse().getContentAsString();
        assertThat(body).startsWith("event:status");
        assertThat(body).contains("event:RUN_STARTED", "event:AGENT_STARTED", "event:RUN_RETRYING", "event:RUN_FAILED");
        assertThat(body).doesNotContain("cli-123", "999999");
    }

    @Test
    void streamOfUnknownSourceIs404() throws Exception {
        mvc.perform(get("/api/sources/424242/events")).andExpect(status().isNotFound())
                .andExpect(content().string(containsString("not found")));
    }
}
