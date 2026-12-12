# syntax=docker/dockerfile:1.7
FROM eclipse-temurin:21-jdk AS deps
WORKDIR /app
# The Maven wrapper needs unzip to download the .zip whose SHA-256 is pinned.
RUN apt-get update && apt-get install -y --no-install-recommends make unzip && rm -rf /var/lib/apt/lists/*
COPY mvnw pom.xml ./
COPY .mvn .mvn
RUN ./mvnw -q dependency:go-offline

FROM deps AS test
# CI passes DB_PASSWORD in clear text to this image only; runtime requires DB_PASSWORD_FILE (R12).
ENV ACADEMICO_ALLOW_PLAIN_DB_PASSWORD=true
COPY . .
CMD ["make", "ci"]

FROM deps AS build
COPY src src
RUN ./mvnw -q package -DskipTests

FROM eclipse-temurin:21-jre AS runtime
WORKDIR /app
COPY --from=build /app/target/*.jar app.jar
RUN useradd -r -u 10001 svc
USER 10001
# Flyway corre en el contenedor *-migrate (spring.flyway.enabled=false en la app)
HEALTHCHECK --interval=10s --timeout=5s --start-period=40s --start-interval=2s \
  CMD wget -qO- http://127.0.0.1:8080/actuator/health || exit 1
ENTRYPOINT ["java", "-jar", "app.jar"]
