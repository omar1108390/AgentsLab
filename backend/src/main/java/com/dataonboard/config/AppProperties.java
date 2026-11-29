package com.dataonboard.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

/** Settings under {@code app.*} in application.yml. */
@ConfigurationProperties(prefix = "app")
public record AppProperties(
        String agentApiUrl,
        String internalToken,
        String eventsChannel,
        String corsOrigins,
        long maxUploadBytes,
        int apiImportTimeoutSeconds,
        int sseTimeoutMinutes,
        Minio minio) {

    public record Minio(String endpoint, String accessKey, String secretKey, String bucket) {
    }
}
