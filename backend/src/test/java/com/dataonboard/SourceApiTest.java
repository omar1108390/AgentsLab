package com.dataonboard;

import com.dataonboard.service.StorageService;
import com.sun.net.httpserver.HttpServer;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.MediaType;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;

import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.verify;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

@SpringBootTest
@ActiveProfiles("test")
@AutoConfigureMockMvc
class SourceApiTest {

    static HttpServer fakeApi;

    @Autowired
    MockMvc mvc;

    @MockitoBean
    StorageService storage;

    @BeforeAll
    static void startFakeApi() throws Exception {
        fakeApi = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        fakeApi.createContext("/users", ex -> {
            byte[] body = "[{\"id\":1,\"name\":\"A\"},{\"id\":2,\"name\":\"B\"}]".getBytes(StandardCharsets.UTF_8);
            ex.sendResponseHeaders(200, body.length);
            ex.getResponseBody().write(body);
            ex.close();
        });
        fakeApi.createContext("/broken", ex -> {
            byte[] body = "<html>oops</html>".getBytes(StandardCharsets.UTF_8);
            ex.sendResponseHeaders(200, body.length);
            ex.getResponseBody().write(body);
            ex.close();
        });
        fakeApi.start();
    }

    @AfterAll
    static void stopFakeApi() {
        fakeApi.stop(0);
    }

    @Test
    void uploadCsvThenListAndGet() throws Exception {
        var file = new MockMultipartFile("file", "my sales.csv", "text/csv", "id,amount\n1,2.5\n".getBytes());
        mvc.perform(multipart("/api/sources/upload").file(file))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.status").value("UPLOADED"))
                .andExpect(jsonPath("$.format").value("CSV"))
                .andExpect(jsonPath("$.fileName").value("my_sales.csv"))
                .andExpect(jsonPath("$.sourceType").value("FILE"));
        verify(storage).put(matches("sources/\\d+/my_sales\\.csv"), any(), eq("text/csv"));

        mvc.perform(get("/api/sources")).andExpect(status().isOk())
                .andExpect(jsonPath("$[0].name").value("my_sales.csv"));
    }

    @Test
    void rejectsUnsupportedAndInvalidFiles() throws Exception {
        mvc.perform(multipart("/api/sources/upload")
                        .file(new MockMultipartFile("file", "x.exe", "application/octet-stream", "MZ".getBytes())))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.detail").value(org.hamcrest.Matchers.containsString("CSV and JSON")));
        mvc.perform(multipart("/api/sources/upload")
                        .file(new MockMultipartFile("file", "bad.json", "application/json", "{nope".getBytes())))
                .andExpect(status().isBadRequest());
        mvc.perform(get("/api/sources/999999")).andExpect(status().isNotFound());
    }

    @Test
    void importFromExternalApi() throws Exception {
        String url = "http://127.0.0.1:" + fakeApi.getAddress().getPort() + "/users";
        mvc.perform(post("/api/sources/from-api").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"name\":\"Public users API\",\"url\":\"" + url + "\"}"))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.sourceType").value("API"))
                .andExpect(jsonPath("$.format").value("JSON"))
                .andExpect(jsonPath("$.fileName").value("public_users_api.json"))
                .andExpect(jsonPath("$.originalUrl").value(url));
    }

    @Test
    void importRejectsBadUrlsAndNonJson() throws Exception {
        mvc.perform(post("/api/sources/from-api").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"url\":\"file:///etc/passwd\"}"))
                .andExpect(status().isBadRequest());
        String url = "http://127.0.0.1:" + fakeApi.getAddress().getPort() + "/broken";
        mvc.perform(post("/api/sources/from-api").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"url\":\"" + url + "\"}"))
                .andExpect(status().isBadRequest());
        mvc.perform(post("/api/sources/from-api").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"url\":\"http://127.0.0.1:1/unreachable\"}"))
                .andExpect(status().isBadGateway());
    }
}
