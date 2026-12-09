package io.github.dlroqa.aura

import android.os.Bundle
import androidx.activity.enableEdgeToEdge
import com.getcapacitor.BridgeActivity

class MainActivity : BridgeActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        // Local plugins must be registered before super.onCreate builds the bridge
        // (verified in @capacitor/android 9.1.1 BridgeActivity.onCreate/load).
        registerPlugin(AuraAudioProbePlugin::class.java)
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
    }
}
