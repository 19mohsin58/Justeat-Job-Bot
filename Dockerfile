# Use the official Playwright Python image which comes with Chromium and its OS dependencies pre-installed
FROM mcr.microsoft.com/playwright/python:v1.45.0-jammy

# Set python to run in unbuffered mode (so we see logs in real-time)
ENV PYTHONUNBUFFERED=1

# Disable headless mode (we run headful in Xvfb virtual frame buffer to bypass Cloudflare bot detection!)
ENV PLAYWRIGHT_HEADLESS=false

# Set working directory inside the container
WORKDIR /app

# Copy requirement files first (to optimize Docker build caching)
COPY requirements.txt ./

# Install Python packages
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of the application files
COPY justeat_monitor.py config.json ./

# Run the script inside Xvfb virtual frame buffer (emulates a real monitor screen in memory)
CMD ["xvfb-run", "--server-args=-screen 0 1280x800x24", "python", "-u", "justeat_monitor.py"]
