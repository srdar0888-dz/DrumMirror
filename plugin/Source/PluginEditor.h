#pragma once
#include "PluginProcessor.h"

// La ventana del plugin muestra la misma interfaz de DrumMirror (ui.html), servida por
// dm_servidor.py en http://127.0.0.1:8770. Si no está abierto, el plugin lo arranca.
class DrumMirrorEditor : public juce::AudioProcessorEditor,
                         private juce::Timer
{
public:
    explicit DrumMirrorEditor (DrumMirrorProcessor&);
    ~DrumMirrorEditor() override;
    void paint (juce::Graphics&) override;
    void resized() override;

private:
    void timerCallback() override;
    juce::WebBrowserComponent::Options opciones();

    DrumMirrorProcessor& proc;
    juce::WebBrowserComponent web;
    juce::String aviso { "Abriendo DrumMirror..." };
    std::atomic<int> estadoServidor { 0 };   // 0 = revisando, 1 = listo, -1 = no se pudo
    bool cargada = false;
    int intentos = 0;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (DrumMirrorEditor)
};
