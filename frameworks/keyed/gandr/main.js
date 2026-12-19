import { createCollection } from './collection-bridge.js';
try { globalThis.gooseCollection = await createCollection('./app.wasm'); }
catch (error) { globalThis.gooseCollectionError = String(error); throw error; }
