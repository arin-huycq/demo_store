package com.quochuy.ai.chat;

import com.quochuy.mybatis.typehandler.UUIDTypeHandler;
import com.zaxxer.hikari.HikariConfig;
import com.zaxxer.hikari.HikariDataSource;
import org.apache.ibatis.session.SqlSessionFactory;
import org.mybatis.spring.SqlSessionFactoryBean;
import org.mybatis.spring.annotation.MapperScan;
import org.springframework.context.annotation.Bean;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.core.io.ClassPathResource;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DataSourceTransactionManager;
import org.springframework.jdbc.datasource.init.ResourceDatabasePopulator;
import org.springframework.jdbc.datasource.init.ScriptUtils;
import org.springframework.transaction.annotation.EnableTransactionManagement;

import javax.sql.DataSource;
import java.util.UUID;

/** Only the local, disposable BE-01 database. Never reads the Store datasource settings. */
@TestConfiguration(proxyBeanMethods = false)
@EnableTransactionManagement
@MapperScan({"com.quochuy.chat.conversation.mapper", "com.quochuy.chat.message.mapper",
		"com.quochuy.ai.chat.mapper", "com.quochuy.ai.cache.mapper", "com.quochuy.ai.faq.mapper",
		"com.quochuy.notification.mapper"})
class Be01Database {
	@Bean(destroyMethod = "close")
	HikariDataSource dataSource() {
		String testPort = System.getenv("BE01_TEST_PORT");
		if (testPort == null || testPort.isBlank()) {
			throw new IllegalStateException("Set BE01_TEST_PORT to the disposable PostgreSQL container port");
		}
		int port = Integer.parseInt(testPort);
		String schema = "be01_" + UUID.randomUUID().toString().replace("-", "");
		HikariConfig config = new HikariConfig();
		config.setJdbcUrl("jdbc:postgresql://127.0.0.1:" + port + "/be01_test?currentSchema=" + schema);
		config.setUsername("be01");
		config.setPassword("be01-test-only");
		config.setMaximumPoolSize(3);
		config.setConnectionTimeout(3000);
		HikariDataSource pool = new HikariDataSource(config);
		try {
			new JdbcTemplate(pool).execute("CREATE SCHEMA " + schema);
			var schemaScripts = new ResourceDatabasePopulator(
					new ClassPathResource("be01/chat-fixture.sql"),
					new ClassPathResource("db/chat/01-chat.sql"),
					new ClassPathResource("db/chat/02-chat-support.sql"),
					new ClassPathResource("db/be01-ai-reply-requests.sql")
			);
			// Let PostgreSQL parse the semicolons inside DO blocks.
			schemaScripts.setSeparator(ScriptUtils.EOF_STATEMENT_SEPARATOR);
			schemaScripts.execute(pool);
			return pool;
		} catch (RuntimeException ex) {
			pool.close();
			throw ex;
		}
	}

	@Bean
	DataSourceTransactionManager transactionManager(DataSource dataSource) {
		return new DataSourceTransactionManager(dataSource);
	}

	@Bean
	SqlSessionFactory sqlSessionFactory(DataSource dataSource) throws Exception {
		SqlSessionFactoryBean factory = new SqlSessionFactoryBean();
		factory.setDataSource(dataSource);
		var settings = new org.apache.ibatis.session.Configuration();
		settings.setMapUnderscoreToCamelCase(true);
		factory.setConfiguration(settings);
		factory.setTypeHandlers(new UUIDTypeHandler());
		factory.setMapperLocations(
				new ClassPathResource("mapper/ConversationMapper.xml"),
				new ClassPathResource("mapper/ConversationParticipantMapper.xml"),
				new ClassPathResource("mapper/DirectConversationPairMapper.xml"),
				new ClassPathResource("mapper/AiConversationPairMapper.xml"),
				new ClassPathResource("mapper/NotificationMapper.xml"),
				new ClassPathResource("mapper/AiAnswerCacheMapper.xml"),
				new ClassPathResource("mapper/FaqEntryMapper.xml"),
				new ClassPathResource("mapper/MessageMapper.xml"),
				new ClassPathResource("mapper/AiReplyRequestMapper.xml"),
				new ClassPathResource("mapper/AiMessageUsageMapper.xml")
		);
		return factory.getObject();
	}
}
