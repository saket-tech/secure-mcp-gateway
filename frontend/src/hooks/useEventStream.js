import { useEffect, useState } from 'react';

const EVENT_TYPES = [
  'approval_created',
  'approval_updated',
  'policy_updated',
  'github_webhook',
  'tool_executed',
  'rate_limited',
];

export function useEventStream(onEvent) {
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    const es = new EventSource('/events/stream');

    es.addEventListener('connected', () => setConnected(true));
    es.onerror = () => setConnected(false);

    const handlers = EVENT_TYPES.map((type) => {
      const fn = (evt) => {
        try {
          const parsed = JSON.parse(evt.data);
          onEvent(type, parsed);
        } catch {
          // ignore malformed frames
        }
      };
      es.addEventListener(type, fn);
      return { type, fn };
    });

    return () => {
      handlers.forEach(({ type, fn }) => es.removeEventListener(type, fn));
      es.close();
    };
  }, [onEvent]);

  return connected;
}
