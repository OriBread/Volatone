import { act, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import App from './App'
import { FakeWebSocket } from './test/fakeWebSocket'

describe('App', () => {
  beforeEach(() => {
    FakeWebSocket.instances = []
    vi.stubGlobal('WebSocket', FakeWebSocket)
  })
  afterEach(() => vi.unstubAllGlobals())

  it('opens the stream socket on mount and renders the ready-empty shell', () => {
    render(<App />)

    // Socket up: the root is live, not a mock. >0 (not ===1) because StrictMode
    // mounts effects twice in test.
    expect(FakeWebSocket.instances.length).toBeGreaterThan(0)

    // Shell present with nothing filled yet.
    expect(screen.getByRole('button', { name: 'Sound' })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Piano roll' })).toBeInTheDocument()
    // LiveFeed AND TradeChart both render "Waiting for data…" when empty, so use
    // getAllByText — a single getByText would fail on two matches.
    expect(screen.getAllByText('Waiting for data…').length).toBeGreaterThan(0)
  })

  it('renders lanes spanning the engine scale before any data arrives', () => {
    render(<App />)

    expect(screen.getByText('C4')).toBeInTheDocument()
    expect(screen.getByText('C5')).toBeInTheDocument()
    expect(screen.getByText('A#5')).toBeInTheDocument()
  })

  it('shows the WebSocket connection state in the header', () => {
    render(<App />)

    const status = screen.getByRole('status', { name: 'Data stream connection' })
    expect(status).toHaveTextContent('Connecting')

    act(() => FakeWebSocket.instances[0].open())
    expect(status).toHaveTextContent('Live')

    act(() => FakeWebSocket.instances[0].close())
    expect(status).toHaveTextContent('Reconnecting')
  })
})
