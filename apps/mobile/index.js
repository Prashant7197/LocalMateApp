import { registerRootComponent } from "expo";
import { ExpoRoot } from "expo-router";

// Keep the route path literal: Metro statically expands require.context.
const routeContext = require.context("./app");

export function App() {
  return <ExpoRoot context={routeContext} />;
}

registerRootComponent(App);
