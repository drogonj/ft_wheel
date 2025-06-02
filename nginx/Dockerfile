FROM nginx:1.28-alpine-slim

RUN apk update && apk add openssl && \
    mkdir -p /etc/nginx/ssl && \
    openssl req -x509 -nodes -out /etc/nginx/ssl/ft_wheel.crt -keyout /etc/nginx/ssl/ft_wheel.key -subj "/C=FR/ST=IDF/L=Mulhouse/O=42/OU=42/UID=ngalzand"

WORKDIR /opt

RUN apk add --no-cache libtool autoconf build-base pcre-dev zlib-dev openssl-dev libxml2-dev geoip-dev lmdb-dev yajl-dev curl-dev pcre2-dev pkgconf libxslt-dev gd-dev automake git linux-headers

RUN git clone https://github.com/owasp-modsecurity/ModSecurity

RUN git clone https://github.com/owasp-modsecurity/ModSecurity-nginx.git

RUN cd ModSecurity && \
    git submodule init && \
    git submodule update

RUN cd ModSecurity && \
    ./build.sh && \
    ./configure
    
RUN cd ModSecurity && \
    make

RUN cd ModSecurity && \    
    make install

RUN wget https://nginx.org/download/nginx-1.28.0.tar.gz && \
    tar -xzvf nginx-1.28.0.tar.gz

RUN cd nginx-1.28.0 && \
    ./configure --with-compat --add-dynamic-module=/opt/ModSecurity-nginx && \
    make && \
    make modules && \
    cp objs/ngx_http_modsecurity_module.so /etc/nginx/modules/

RUN cp /opt/ModSecurity/modsecurity.conf-recommended /etc/nginx/modsecurity.conf && \
    cp /opt/ModSecurity/unicode.mapping /etc/nginx/unicode.mapping && \
    sed -i 's/SecRuleEngine DetectionOnly/SecRuleEngine On/' /etc/nginx/modsecurity.conf && \
    echo "Include owasp-crs/crs-setup.conf" >> /etc/nginx/modsecurity.conf && \
    echo "Include owasp-crs/rules/*.conf" >> /etc/nginx/modsecurity.conf

RUN git clone https://github.com/coreruleset/coreruleset.git /etc/nginx/owasp-crs && \
    cp /etc/nginx/owasp-crs/crs-setup.conf.example /etc/nginx/owasp-crs/crs-setup.conf

RUN sed -i 's/SecDebugLogLevel 0/SecDebugLogLevel 3/' /etc/nginx/modsecurity.conf && \
    echo 'SecAction \
    "id:900110,\
    phase:1,\
    nolog,\
    pass,\
    t:none,\
    setvar:tx.outbound_anomaly_score_threshold=10, \
    setvar:tx.outbound_anomaly_score_threshold=10"' >> /etc/nginx/owasp-crs/crs-setup.conf

COPY ./nginx.conf /etc/nginx/nginx.conf
COPY ./ft_wheel.conf /etc/nginx/conf.d/default.conf

