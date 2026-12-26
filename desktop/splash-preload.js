'use strict';

const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('auralisSplash', {
  onStatus: (callback) => {
    if (typeof callback !== 'function') return;
    ipcRenderer.on('splash:status', (_event, status) => callback(status || {}));
  },
  retry: () => ipcRenderer.send('splash:retry'),
  openLogs: () => ipcRenderer.send('splash:open-logs'),
  quit: () => ipcRenderer.send('splash:quit'),
});
