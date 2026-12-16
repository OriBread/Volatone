# 7. Backend implements single-stream broadcasting; Frontend uses one custom hook to get and parse data, and one component to draw said data

Status: accepted

## Context
For Volatone's MVP, when a client loads the webpage, the frontend should automatically set up a WebSocket connection to a real-time data stream. There is only one source data stream WebSocket API to connect to. By default, this connection starts on load and persists while the page is open.


## Decision
The backend's connection manager is simple, putting any newly established ws channels onto a list. Messages sent to the clients originate from the background process (to be replaced with the API) triggering the connection manager to broadcast the new payload.

The frontend utilises a custom `useVolatoneStream` hook which sets up and manages the persistent connection with exponential backoff and jitter. The hook passes each valid incoming event to a callback and exposes the latest event state to React.

## Consequences
Straightforward and simple connection management system, easy to replace internal engine mechanics. However, in the future where I'd like to support multiplexing multiple data streams and clients accessing different data streams simultaneously, a different/extended architecture would need to be used to address the scaling bottleneck.

The frontend has direct coupling to this core flow. The hot path assumes a specific endpoint and payload structure, both of which will need to be configured or replaced when we move to add more data streams.
