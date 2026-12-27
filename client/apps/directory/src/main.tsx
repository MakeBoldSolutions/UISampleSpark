import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { App } from './App';

// No stylesheet is imported here: the server links the chosen theme in the page head.
createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>);
