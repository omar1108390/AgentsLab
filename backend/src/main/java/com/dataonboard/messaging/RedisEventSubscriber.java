package com.dataonboard.messaging;

import com.dataonboard.config.AppProperties;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.core.task.SimpleAsyncTaskExecutor;
import org.springframework.data.redis.connection.RedisConnectionFactory;
import org.springframework.data.redis.listener.ChannelTopic;
import org.springframework.data.redis.listener.RedisMessageListenerContainer;

import java.nio.charset.StandardCharsets;
import java.util.concurrent.Executors;

/**
 * Subscribes to the workers' event channel. Messages are handled on ONE thread so events of a run
 * are applied in the order they were published (RUN_STARTED before AGENT_STARTED...).
 */
@Configuration
@ConditionalOnProperty(name = "app.redis-listener-enabled", havingValue = "true", matchIfMissing = true)
public class RedisEventSubscriber {

    @Bean
    RedisMessageListenerContainer redisEventListener(RedisConnectionFactory factory, RunEventService events,
                                                     AppProperties props) {
        RedisMessageListenerContainer container = new RedisMessageListenerContainer();
        container.setConnectionFactory(factory);
        container.setTaskExecutor(Executors.newSingleThreadExecutor(r -> new Thread(r, "redis-events")));
        container.setSubscriptionExecutor(new SimpleAsyncTaskExecutor("redis-subscription-"));
        container.addMessageListener(
                (message, pattern) -> events.onMessage(new String(message.getBody(), StandardCharsets.UTF_8)),
                new ChannelTopic(props.eventsChannel()));
        container.setRecoveryInterval(5000);  // Redis restart: resubscribe every 5 s
        return container;
    }
}
