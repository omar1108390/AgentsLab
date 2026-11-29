package com.dataonboard.service;

import com.dataonboard.config.AppProperties;
import com.dataonboard.web.ApiException;
import io.minio.*;
import io.minio.errors.MinioException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;

import java.io.ByteArrayInputStream;
import java.io.InputStream;

/** Files in MinIO: uploaded sources and generated artifacts. */
@Service
public class StorageService {

    private static final Logger log = LoggerFactory.getLogger(StorageService.class);

    private final MinioClient client;
    private final String bucket;
    private volatile boolean bucketChecked;

    public StorageService(AppProperties props) {
        AppProperties.Minio m = props.minio();
        this.client = MinioClient.builder().endpoint(m.endpoint()).credentials(m.accessKey(), m.secretKey()).build();
        this.bucket = m.bucket();
    }

    /** The URI the agents use to read an object: s3://bucket/key */
    public String uri(String key) {
        return "s3://" + bucket + "/" + key;
    }

    public void put(String key, byte[] data, String contentType) {
        ensureBucket();
        try {
            client.putObject(PutObjectArgs.builder().bucket(bucket).object(key)
                    .stream(new ByteArrayInputStream(data), (long) data.length, -1L)
                    .contentType(contentType == null ? "application/octet-stream" : contentType)
                    .build());
        } catch (MinioException e) {
            throw storageError("store", key, e);
        }
    }

    public InputStream get(String key) {
        try {
            return client.getObject(GetObjectArgs.builder().bucket(bucket).object(key).build());
        } catch (MinioException e) {
            throw storageError("read", key, e);
        }
    }

    public void delete(String key) {
        try {
            client.removeObject(RemoveObjectArgs.builder().bucket(bucket).object(key).build());
        } catch (MinioException e) {
            log.warn("could not delete {}: {}", key, e.getMessage());
        }
    }

    private void ensureBucket() {
        if (bucketChecked) {
            return;
        }
        try {
            if (!client.bucketExists(BucketExistsArgs.builder().bucket(bucket).build())) {
                client.makeBucket(MakeBucketArgs.builder().bucket(bucket).build());
            }
            bucketChecked = true;
        } catch (MinioException e) {
            throw storageError("create bucket", bucket, e);
        }
    }

    private ApiException storageError(String action, String key, Exception e) {
        log.error("storage: cannot {} {}: {}", action, key, e.getMessage());
        return new ApiException(HttpStatus.SERVICE_UNAVAILABLE, "Object storage error: cannot " + action + " " + key);
    }
}
