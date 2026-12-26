'use strict';

const { contextBridge, ipcRenderer } = require('electron');

/**
 * The only surface the studio UI sees from the desktop shell. Everything is an
 * explicit, argument-checked IPC call — no Node APIs leak into the page.
 */
contextBridge.exposeInMainWorld('auralis', {
  info: () => ipcRenderer.invoke('auralis:info'),
  openFolder: (kind) => ipcRenderer.invoke('auralis:open-folder', String(kind || 'data')),
  openExternal: (url) => ipcRenderer.invoke('auralis:open-external', String(url || '')),
  copy: (text) => ipcRenderer.invoke('auralis:copy', String(text ?? '')),
  mcpClients: () => ipcRenderer.invoke('auralis:mcp-clients'),
  registerMcp: (id) => ipcRenderer.invoke('auralis:mcp-register', String(id || '')),
  unregisterMcp: (id) => ipcRenderer.invoke('auralis:mcp-unregister', String(id || '')),
  onMenuAction: (callback) => {
    if (typeof callback !== 'function') return () => {};
    const listener = (_event, action) => callback(String(action || ''));
    ipcRenderer.on('auralis:menu', listener);
    return () => ipcRenderer.removeListener('auralis:menu', listener);
  },
});
