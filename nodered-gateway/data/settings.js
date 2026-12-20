module.exports = {
  flowFile: "flows.json",
  credentialSecret: process.env.NODERED_CREDENTIAL_SECRET,
  uiPort: 1880,
  adminAuth: {
    type: "credentials",
    users: [{ username: process.env.NR_ADMIN_USER, password: process.env.NR_ADMIN_HASH, permissions: "*" }]
  },
  httpNodeAuth: { user: process.env.NR_UI_USER, pass: process.env.NR_UI_HASH },
  contextStorage: { default: { module: "localfilesystem" } },
  logging: { console: { level: "info", metrics: false, audit: false } }
};
