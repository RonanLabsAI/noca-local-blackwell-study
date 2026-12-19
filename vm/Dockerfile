FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    wget \
    gnupg \
    openssl \
    lsof \
    jq \
    sqlite3 \
    xvfb \
    xfce4 \
    xfce4-terminal \
    xfce4-screenshooter \
    dbus-x11 \
    at-spi2-core \
    libatk-bridge2.0-0 \
    libatk1.0-0 \
    libatspi2.0-0 \
    x11-utils \
    x11-xserver-utils \
    xdotool \
    wmctrl \
    scrot \
    imagemagick \
    xterm \
    python3 \
    python3-tk \
    python3-dev \
    python3-gi \
    gir1.2-atspi-2.0 \
    python3-pip \
    python3-openpyxl \
    python3-pil \
    libnss3 \
    libnspr4 \
    libdrm2 \
    libxkbcommon0 \
    libgtk-3-0 \
    libgbm1 \
    libasound2t64 \
    fonts-dejavu-core \
    fonts-liberation \
    libreoffice-calc \
    libreoffice-writer \
    gimp \
    git \
    procps \
    net-tools \
    iproute2 \
    unzip \
    zip \
    && rm -rf /var/lib/apt/lists/*

# Install Google Chrome stable (.deb avoids Ubuntu 24.04 snapd requirement inside Docker)
RUN wget -q https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb -O /tmp/chrome.deb \
    && apt-get update \
    && apt-get install -y --no-install-recommends /tmp/chrome.deb \
    && rm -f /tmp/chrome.deb \
    && rm -rf /var/lib/apt/lists/*

# Create non-root desktop user
RUN userdel -r ubuntu 2>/dev/null || true \
    && useradd -m -s /bin/bash -u 1000 nocauser \
    && mkdir -p /home/nocauser/Desktop /home/nocauser/Documents /home/nocauser/Downloads /opt/noca-controllers \
    && chown -R nocauser:nocauser /home/nocauser /opt/noca-controllers

COPY controllers/ /opt/noca-controllers/
COPY vm/entrypoint.sh /opt/noca-controllers/entrypoint.sh
RUN chmod +x /opt/noca-controllers/entrypoint.sh /opt/noca-controllers/computer_controller \
    /opt/noca-controllers/browser_controller /opt/noca-controllers/terminal_controller \
    && chown -R nocauser:nocauser /opt/noca-controllers

USER nocauser
WORKDIR /home/nocauser

EXPOSE 8000 8001 8002
ENTRYPOINT ["/opt/noca-controllers/entrypoint.sh"]
