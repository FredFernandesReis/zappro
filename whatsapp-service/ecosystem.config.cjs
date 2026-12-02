module.exports = {
  apps: [
    {
      name: "zappro-whatsapp",
      script: "server.js",
      cwd: __dirname,
      instances: 1,
      exec_mode: "fork",
      autorestart: true,
      watch: false,
      max_memory_restart: "500M",
      env: {
        NODE_ENV: "production",
        PORT: 3001,
        // Set API_SECRET in the environment before starting PM2.
        DJANGO_WEBHOOK_URL: "http://127.0.0.1:8001/whatsapp/webhook/",
      },
    },
  ],
};
