package com.dataonboard;

import com.dataonboard.service.AgentClient;
import com.dataonboard.service.StorageService;
import com.dataonboard.web.ApiException;
import com.jayway.jsonpath.JsonPath;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

import java.io.ByteArrayInputStream;

import static org.hamcrest.Matchers.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.doAnswer;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

/** Upload -> analyze -> worker callback -> report -> artifacts -> review, with the Agent API mocked. */
@SpringBootTest
@ActiveProfiles("test")
@AutoConfigureMockMvc
class AnalysisFlowTest {

    @Autowired
    MockMvc mvc;

    @MockitoBean
    StorageService storage;

    @MockitoBean
    AgentClient agents;

    long upload() throws Exception {
        when(storage.uri(anyString())).thenAnswer(i -> "s3://dataonboard/" + i.getArgument(0));
        String body = mvc.perform(multipart("/api/sources/upload")
                        .file(new MockMultipartFile("file", "t.csv", "text/csv", "id\n1\n".getBytes())))
                .andExpect(status().isCreated()).andReturn().getResponse().getContentAsString();
        return ((Number) JsonPath.read(body, "$.id")).longValue();
    }

    long analyze(long sourceId) throws Exception {
        doAnswer(i -> {
            AgentClient.RunRequest r = i.getArgument(0);
            return new AgentClient.RunAccepted(r.runId(), "task-" + r.runId(), "QUEUED");
        }).when(agents).enqueue(any());
        String body = mvc.perform(post("/api/sources/" + sourceId + "/analyze"))
                .andExpect(status().isAccepted())
                .andExpect(jsonPath("$.status").value("QUEUED"))
                .andReturn().getResponse().getContentAsString();
        return ((Number) JsonPath.read(body, "$.runId")).longValue();
    }

    static String result(long runId, long sourceId) {
        return """
                {"run_id": "%d", "source_id": "%d", "status": "DONE", "attempt": 1, "duration_ms": 900,
                 "trace_id": "abc123", "trace_url": "https://cloud.langfuse.com/project/p/traces/abc123",
                 "readiness": {"readiness_score": 89, "status": "conditionally_ready", "issues": ["x"]},
                 "errors": [],
                 "agent_results": [
                   {"agent_name": "schema", "status": "DONE", "duration_ms": 300,
                    "output": {"row_count": 1, "columns": [{"name": "id", "type": "integer"}]}},
                   {"agent_name": "quality", "status": "DONE", "duration_ms": 200, "output": {"missing_values": 0}},
                   {"agent_name": "readiness", "status": "DONE", "duration_ms": 1,
                    "output": {"readiness_score": 89, "status": "conditionally_ready"}},
                   {"agent_name": "preparation", "status": "DONE", "duration_ms": 40,
                    "output": [{"type": "SQL", "file_name": "create_table.sql", "size_bytes": 20}]}
                 ],
                 "artifacts": [
                   {"type": "SQL", "file_name": "create_table.sql", "content_type": "application/sql",
                    "size_bytes": 20, "content": "CREATE TABLE t (id BIGINT);"},
                   {"type": "REPORT", "file_name": "quality_report.md", "content_type": "text/markdown",
                    "size_bytes": 8, "content": "# Report"}
                 ]}""".formatted(runId, sourceId);
    }

    @Test
    void fullFlow() throws Exception {
        long sourceId = upload();
        long runId = analyze(sourceId);

        mvc.perform(get("/api/sources/" + sourceId)).andExpect(jsonPath("$.status").value("QUEUED"))
                .andExpect(jsonPath("$.latestRun.id").value(runId));
        // a second click while queued is refused
        mvc.perform(post("/api/sources/" + sourceId + "/analyze")).andExpect(status().isConflict());
        // no report before the run is done
        mvc.perform(get("/api/sources/" + sourceId + "/report")).andExpect(status().isNotFound());

        // worker callback: wrong token, then right token (twice: idempotent)
        mvc.perform(post("/internal/runs/" + runId + "/result").header("X-Internal-Token", "wrong")
                        .contentType(MediaType.APPLICATION_JSON).content(result(runId, sourceId)))
                .andExpect(status().isUnauthorized());
        for (int i = 0; i < 2; i++) {
            mvc.perform(post("/internal/runs/" + runId + "/result").header("X-Internal-Token", "test-token")
                            .contentType(MediaType.APPLICATION_JSON).content(result(runId, sourceId)))
                    .andExpect(status().isOk()).andExpect(jsonPath("$.status").value("DONE"));
        }

        mvc.perform(get("/api/sources/" + sourceId + "/report"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.source.status").value("AWAITING_REVIEW"))
                .andExpect(jsonPath("$.run.readinessScore").value(89))
                .andExpect(jsonPath("$.run.traceUrl").value(containsString("abc123")))
                .andExpect(jsonPath("$.schema.columns[0].name").value("id"))
                .andExpect(jsonPath("$.readiness.status").value("conditionally_ready"))
                .andExpect(jsonPath("$.agents", hasSize(4)))
                .andExpect(jsonPath("$.artifacts", hasSize(2)));

        String arts = mvc.perform(get("/api/sources/" + sourceId + "/artifacts"))
                .andExpect(jsonPath("$", hasSize(2))).andReturn().getResponse().getContentAsString();
        int artifactId = JsonPath.read(arts, "$[0].id");
        when(storage.get(anyString())).thenReturn(new ByteArrayInputStream("CREATE TABLE t (id BIGINT);".getBytes()));
        mvc.perform(get("/api/artifacts/" + artifactId + "/download"))
                .andExpect(status().isOk())
                .andExpect(header().string("Content-Disposition", containsString("create_table.sql")))
                .andExpect(content().string(startsWith("CREATE TABLE")));

        mvc.perform(get("/api/sources/" + sourceId + "/status"))
                .andExpect(jsonPath("$.runStatus").value("DONE")).andExpect(jsonPath("$.step").value(4));

        // review: reject, then it cannot be reviewed again until re-analyzed
        mvc.perform(post("/api/sources/" + sourceId + "/review").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"decision\":\"REJECTED\",\"comment\":\"Fix dates first\"}"))
                .andExpect(status().isCreated()).andExpect(jsonPath("$.runId").value(runId));
        mvc.perform(get("/api/sources/" + sourceId)).andExpect(jsonPath("$.status").value("REJECTED"));
        mvc.perform(post("/api/sources/" + sourceId + "/review").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"decision\":\"APPROVED\"}"))
                .andExpect(status().isConflict());
        // REJECTED -> QUEUED: re-analysis is allowed
        long run2 = analyze(sourceId);
        mvc.perform(get("/api/sources/" + sourceId + "/runs")).andExpect(jsonPath("$", hasSize(2)))
                .andExpect(jsonPath("$[0].id").value(run2));
    }

    @Test
    void failedRunAndAgentApiDown() throws Exception {
        long sourceId = upload();
        long runId = analyze(sourceId);
        mvc.perform(post("/internal/runs/" + runId + "/result").header("X-Internal-Token", "test-token")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"status\":\"FAILED\",\"errors\":[{\"agent\":\"schema\",\"error\":\"bad file\"}]}"))
                .andExpect(status().isOk());
        mvc.perform(get("/api/sources/" + sourceId)).andExpect(jsonPath("$.status").value("FAILED"))
                .andExpect(jsonPath("$.latestRun.errorMessage").value("schema: bad file"));

        doThrow(new ApiException(HttpStatus.SERVICE_UNAVAILABLE, "down")).when(agents).enqueue(any());
        mvc.perform(post("/api/sources/" + sourceId + "/analyze")).andExpect(status().isServiceUnavailable());
        mvc.perform(get("/api/sources/" + sourceId)).andExpect(jsonPath("$.status").value("FAILED"));
        mvc.perform(post("/api/sources/" + sourceId + "/review").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"decision\":\"APPROVED\"}"))
                .andExpect(status().isConflict());
    }
}
