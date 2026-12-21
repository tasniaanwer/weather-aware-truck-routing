import { Component, type ReactNode } from 'react'

/** Keeps the routes and checkpoints usable when the map cannot run, e.g. without WebGL. */
export class MapBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  render() {
    if (!this.state.failed) return this.props.children
    return (
      <div className="map map-failed">
        <p>The map could not load in this browser. Routes and checkpoints still work.</p>
      </div>
    )
  }
}
