# syntax=docker/dockerfile:1
# SPDX-License-Identifier: Apache-2.0
FROM ubuntu:24.04 AS studio
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl git unzip xz-utils libglu1-mesa zip \
    && rm -rf /var/lib/apt/lists/*
RUN git clone --depth 1 --branch 3.44.8 https://github.com/flutter/flutter.git /flutter
ENV PATH="/flutter/bin:${PATH}" FLUTTER_SUPPRESS_ANALYTICS=true
WORKDIR /src/frontend
COPY frontend/ ./
RUN flutter pub get --enforce-lockfile && flutter build web --release --no-pub --base-href /studio/ --no-web-resources-cdn

FROM eclipse-temurin:27.0.1.1_4-jdk-resolute AS server
RUN apt-get update && apt-get install -y --no-install-recommends maven python3 && rm -rf /var/lib/apt/lists/*
WORKDIR /src
COPY pom.xml LICENSE NOTICE THIRD-PARTY-NOTICES ./
COPY libraries/ libraries/
COPY ontology/ ontology/
COPY licenses/ licenses/
COPY config/ config/
COPY docs/ docs/
COPY infrastructure/docker/Dockerfile infrastructure/docker/Dockerfile
COPY examples/semantic-mapping/ examples/semantic-mapping/
COPY tests/governed-import-publication/ tests/governed-import-publication/
COPY tests/packaging/ tests/packaging/
RUN --mount=type=cache,target=/root/.m2 mvn -B -ntp -DskipTests clean package
COPY --from=studio /src/frontend/build/web frontend/build/web
RUN python3 tests/packaging/licenses.py --stage /payload --studio

FROM eclipse-temurin:27.0.1.1_4-jre-alpine-3.24
WORKDIR /opt/karabakom
COPY --from=server /payload/ ./
RUN grep -E '^(P|V|L):' /lib/apk/db/installed | paste - - - | cmp - notices/licenses/alpine/packages.tsv \
    && test -s /opt/java/openjdk/NOTICE && test -s /opt/java/openjdk/legal/java.base/LICENSE \
    && mkdir -p /var/lib/karabakom /var/log/karabakom \
    && chown 10001:10001 /var/lib/karabakom /var/log/karabakom \
    && chmod 700 /var/lib/karabakom /var/log/karabakom
COPY --chmod=755 infrastructure/docker/entrypoint.sh infrastructure/docker/quickstart/start.sh ./
USER 10001:10001
ENV JAVA_TOOL_OPTIONS="-XX:MaxRAMPercentage=70 -XX:+ExitOnOutOfMemoryError"
ENTRYPOINT ["/opt/karabakom/start.sh"]
