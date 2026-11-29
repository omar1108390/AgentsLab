package com.dataonboard.service;

import com.dataonboard.config.AppProperties;
import com.dataonboard.web.ApiException;
import com.fasterxml.jackson.annotation.JsonProperty;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;

/** HTTP client of the FastAPI Agent API (POST /agents/run only enqueues; it answers in milliseconds). */
@Service
public class AgentClient {

    private static final Logger log = LoggerFactory.getLogger(AgentClient.class);

    private final RestClient http;

    public AgentClient(AppProperties props, RestClient.Builder builder) {
        SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(3000);
        factory.setReadTimeout(10000);
        this.http = builder.baseUrl(props.agentApiUrl()).requestFactory(factory).build();
    }

    public record RunRequest(@JsonProperty("run_id") String runId,
                             @JsonProperty("source_id") String sourceId,
                             @JsonProperty("file_path") String filePath,
                             @JsonProperty("source_name") String sourceName,
                             @JsonProperty("source_type") String sourceType) {
    }

    public record RunAccepted(@JsonProperty("run_id") String runId,
                              @JsonProperty("celery_task_id") String celeryTaskId,
                              String status) {
    }

    public RunAccepted enqueue(RunRequest request) {
        try {
            RunAccepted accepted = http.post().uri("/agents/run")
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(request)
                    .retrieve()
                    .body(RunAccepted.class);
            if (accepted == null) {
                throw new ApiException(HttpStatus.BAD_GATEWAY, "Empty answer from the Agent API");
            }
            return accepted;
        } catch (RestClientException e) {
            log.error("Agent API call failed: {}", e.getMessage());
            throw new ApiException(HttpStatus.SERVICE_UNAVAILABLE, "The Agent API is unavailable: " + e.getMessage());
        }
    }
}
