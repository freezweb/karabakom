# SPDX-License-Identifier: Apache-2.0
FROM python:3.13-alpine
RUN apk add --no-cache openssl
COPY bootstrap.py /bootstrap.py
ENTRYPOINT ["python", "-B", "/bootstrap.py", "prepare"]
