#pragma once
#include <juce_audio_utils/juce_audio_utils.h>
#include <juce_gui_extra/juce_gui_extra.h>

// Familias de sonidos: cada una puede salir por su propio canal estéreo al mixer.
static const juce::StringArray kFamilias { "Kick", "Snare", "Clap", "Hat", "Tom", "Cymbal", "Perc", "Otros" };

struct Sonido
{
    juce::String nombre;
    juce::AudioBuffer<float> audio;   // estéreo
    double sampleRate = 44100.0;
    float ganancia = 1.0f;
    int familia = 7;
};

struct Kit
{
    juce::String cancion;
    std::vector<Sonido> sonidos;      // sonido k suena con la nota MIDI 36 + k (igual que el MIDI de DrumMirror)
};

class DrumMirrorProcessor : public juce::AudioProcessor
{
public:
    DrumMirrorProcessor();
    ~DrumMirrorProcessor() override = default;

    void prepareToPlay (double sampleRate, int samplesPerBlock) override;
    void releaseResources() override {}
    bool isBusesLayoutSupported (const BusesLayout&) const override;
    void processBlock (juce::AudioBuffer<float>&, juce::MidiBuffer&) override;

    juce::AudioProcessorEditor* createEditor() override;
    bool hasEditor() const override { return true; }

    const juce::String getName() const override { return "DrumMirror"; }
    bool acceptsMidi() const override { return true; }
    bool producesMidi() const override { return false; }
    bool isMidiEffect() const override { return false; }
    double getTailLengthSeconds() const override { return 2.0; }

    int getNumPrograms() override { return 1; }
    int getCurrentProgram() override { return 0; }
    void setCurrentProgram (int) override {}
    const juce::String getProgramName (int) override { return {}; }
    void changeProgramName (int, const juce::String&) override {}

    void getStateInformation (juce::MemoryBlock&) override;
    void setStateInformation (const void*, int) override;

    // Carpeta de DrumMirror (donde están dm_servidor.py y Resultados/)
    static juce::File carpetaApp();      // donde está el programa (dm_servidor.py, ui.html)
    static juce::File carpetaDatos();    // donde están Entrada/ y Resultados/ de este usuario
    static juce::File instalacion();     // /Library/Application Support/DrumMirror
    static bool estaInstalado();
    static juce::File carpetaConfig();   // preferencias y aceptación de términos de este usuario
    // Carga el kit de una canción ya procesada (en segundo plano). Seguro llamarlo desde la ventana.
    void cargarKit (const juce::String& cancion);
    juce::String cancionActual() const;

    juce::AudioParameterBool* multiSalida = nullptr;
    float escalaVentana = 1.0f;   // tamaño de la ventana: 0.75, 1, 1.25 o 1.5 (se guarda con el proyecto)

private:
    static BusesProperties buses();
    struct Voz { int sonido = -1; double pos = 0; float g = 0; };
    void render (juce::AudioBuffer<float>& buffer, const Kit& kit, int ini, int n);

    std::shared_ptr<const Kit> kit;           // se cambia entero (atómico) cuando llega uno nuevo
    std::shared_ptr<const Kit> kitAudio;      // el que usa el hilo de audio
    juce::CriticalSection candado;
    std::array<Voz, 64> voces {};
    int siguienteVoz = 0;
    double srHost = 44100.0;
    juce::String cancion;
    juce::ThreadPool hilos { 1 };

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (DrumMirrorProcessor)
};
