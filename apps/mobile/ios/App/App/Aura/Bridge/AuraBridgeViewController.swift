import Capacitor

/// Registers Aura's local native plugins with the Capacitor bridge
/// (`capacitorDidLoad` runs after the bridge exists and before the web view loads).
final class AuraBridgeViewController: CAPBridgeViewController {
    override func capacitorDidLoad() {
        bridge?.registerPluginInstance(AuraSessionPlugin())
        bridge?.registerPluginInstance(AuraPairingPlugin())
        bridge?.registerPluginInstance(AuraConversationPlugin())
    }
}
