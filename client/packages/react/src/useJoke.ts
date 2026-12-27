import { useState } from 'react';
import { createApiClient, JokeSchema } from '@makeboldspark/core';

const request = createApiClient();

/** Demonstrates a third-party integration using only the same-origin .NET endpoint. */
export function useJoke() {
  const [text, setText] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  return {
    text, error, loading,
    load: async () => {
      setLoading(true);
      setError('');
      try { setText((await request('/api/integrations/joke', JokeSchema)).text); }
      catch (cause) { setError(cause instanceof Error ? cause.message : 'Unable to load a joke.'); }
      finally { setLoading(false); }
    },
  };
}
