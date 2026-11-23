const { contextBridge, ipcRenderer } = require('electron');

const on = (channel) => (fn) => ipcRenderer.on(channel, (_e, payload) => fn(payload));

contextBridge.exposeInMainWorld('arcla', {
  platform: process.platform,
  loadState: () => ipcRenderer.sendSync('state:load'),
  saveState: (data) => ipcRenderer.send('state:save', data),
  saveStateSync: (data) => ipcRenderer.sendSync('state:save-sync', data),
  copy: (text) => ipcRenderer.send('clipboard:write', text),
  windowControl: (action) => ipcRenderer.send('window:control', action),
  setWindowButtons: (visible) => ipcRenderer.send('window:buttons', visible),
  popupMenu: (template) => ipcRenderer.invoke('menu:popup', template),
  suggest: (query) => ipcRenderer.invoke('suggest', query),
  onCommand: on('cmd'),
  onOpenUrl: on('open-url'),
  onSearchText: on('search-text'),
  onToast: on('toast'),
  onWindowState: on('window-state'),
});
