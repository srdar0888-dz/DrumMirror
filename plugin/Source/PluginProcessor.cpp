#include "PluginProcessor.h"
#include "PluginEditor.h"

juce::AudioProcessor::BusesProperties DrumMirrorProcessor::buses()
{
    auto b = BusesProperties()
                 .withOutput ("Main", juce::AudioChannelSet::stereo(), true);
    for (auto& f : kFamilias)
        b = b.withOutput (f, juce::AudioChannelSet::stereo(), false);
    return b;
}

DrumMirrorProcessor::DrumMirrorProcessor() : AudioProcessor (buses())
{
    addParameter (multiSalida = new juce::AudioParameterBool (juce::ParameterID { "multisalida", 1 },
                                                               "Salidas separadas", false));
}

juce::File DrumMirrorProcessor::carpetaApp()
{
    // 1) ruta escrita por el instalador; 2) la carpeta de desarrollo
    auto conf = carpetaConfig().getChildFile ("ruta.txt");
    if (conf.existsAsFile())
    {
        juce::File f (conf.loadFileAsString().trim());
        if (f.isDirectory()) return f;
    }
    // 2) instalado con el instalador .pkg
    if (estaInstalado()) return instalacion().getChildFile ("app");
    // 3) carpeta de desarrollo
    return juce::File::getSpecialLocation (juce::File::userMusicDirectory).getChildFile ("drumkit/DrumMirror ONNX");
}

juce::File DrumMirrorProcessor::instalacion()
{
   #if JUCE_WINDOWS
    return juce::File::getSpecialLocation (juce::File::globalApplicationsDirectory).getChildFile ("DrumMirror");   // C:\Program Files\DrumMirror
   #else
    return juce::File ("/Library/Application Support/DrumMirror");
   #endif
}

juce::File DrumMirrorProcessor::carpetaConfig()
{
   #if JUCE_WINDOWS
    return juce::File::getSpecialLocation (juce::File::userApplicationDataDirectory).getChildFile ("DrumMirror");     // %APPDATA%\DrumMirror
   #else
    return juce::File::getSpecialLocation (juce::File::userApplicationDataDirectory).getChildFile ("Application Support/DrumMirror");
   #endif
}
bool DrumMirrorProcessor::estaInstalado()       { return instalacion().getChildFile ("app/dm_servidor.py").existsAsFile(); }

juce::File DrumMirrorProcessor::carpetaDatos()
{
    // instalado: las canciones y resultados de cada usuario van a ~/Music/DrumMirror
    if (estaInstalado() && carpetaApp() == instalacion().getChildFile ("app"))
        return juce::File::getSpecialLocation (juce::File::userMusicDirectory).getChildFile ("DrumMirror");
    return carpetaApp();
}

bool DrumMirrorProcessor::isBusesLayoutSupported (const BusesLayout& l) const
{
    if (l.getMainOutputChannelSet() != juce::AudioChannelSet::stereo()) return false;
    for (int i = 1; i < l.outputBuses.size(); ++i)
        if (! l.outputBuses[i].isDisabled() && l.outputBuses[i] != juce::AudioChannelSet::stereo()) return false;
    return true;
}

void DrumMirrorProcessor::prepareToPlay (double sr, int) { srHost = sr; }

static int familiaDe (const juce::String& tipo)
{
    auto i = kFamilias.indexOf (tipo);
    return i < 0 ? 7 : i;
}

juce::String DrumMirrorProcessor::cancionActual() const
{
    const juce::ScopedLock sl (candado);
    return cancion;
}

void DrumMirrorProcessor::cargarKit (const juce::String& nombre)
{
    {
        const juce::ScopedLock sl (candado);
        cancion = nombre;
    }
    hilos.addJob ([this, nombre]
    {
        auto dir = carpetaDatos().getChildFile ("Resultados").getChildFile (nombre);
        auto json = juce::JSON::parse (dir.getChildFile ("resultado.json"));
        auto nuevo = std::make_shared<Kit>();
        nuevo->cancion = nombre;
        juce::AudioFormatManager fm;
        fm.registerBasicFormats();
        if (auto* lista = json["sonidos"].getArray())
        {
            for (auto& s : *lista)
            {
                Sonido son;
                son.nombre = s["nombre"].toString();
                son.familia = familiaDe (s["tipo"].toString());
                auto g = s["ganancia"];
                son.ganancia = g.isVoid() ? 1.0f : (float) (double) g;
                std::unique_ptr<juce::AudioFormatReader> r (fm.createReaderFor (dir.getChildFile (s["archivo"].toString())));
                if (r != nullptr)
                {
                    son.sampleRate = r->sampleRate;
                    son.audio.setSize (2, (int) r->lengthInSamples);
                    r->read (&son.audio, 0, (int) r->lengthInSamples, 0, true, true);
                }
                nuevo->sonidos.push_back (std::move (son));
            }
        }
        std::atomic_store (&kit, std::shared_ptr<const Kit> (nuevo));
    });
}

void DrumMirrorProcessor::render (juce::AudioBuffer<float>& buffer, const Kit& k, int ini, int n)
{
    const bool multi = multiSalida->get();
    for (auto& v : voces)
    {
        if (v.sonido < 0 || v.sonido >= (int) k.sonidos.size()) { v.sonido = -1; continue; }
        auto& s = k.sonidos[(size_t) v.sonido];
        auto destino = getBusBuffer (buffer, false, 0);
        if (multi)
        {
            auto bus = 1 + s.familia;
            if (bus < getBusCount (false) && getBus (false, bus)->isEnabled())
                destino = getBusBuffer (buffer, false, bus);
        }
        const double paso = s.sampleRate / srHost;
        const int largo = s.audio.getNumSamples();
        auto* inL = s.audio.getReadPointer (0);
        auto* inR = s.audio.getReadPointer (1);
        auto* outL = destino.getWritePointer (0);
        auto* outR = destino.getWritePointer (1);
        for (int i = ini; i < ini + n; ++i)
        {
            const int a = (int) v.pos;
            if (a + 1 >= largo) { v.sonido = -1; break; }
            const float f = (float) (v.pos - a);
            outL[i] += v.g * (inL[a] + f * (inL[a + 1] - inL[a]));
            outR[i] += v.g * (inR[a] + f * (inR[a + 1] - inR[a]));
            v.pos += paso;
        }
    }
}

void DrumMirrorProcessor::processBlock (juce::AudioBuffer<float>& buffer, juce::MidiBuffer& midi)
{
    juce::ScopedNoDenormals sinDenormales;
    buffer.clear();
    auto actual = std::atomic_load (&kit);
    if (actual != kitAudio)
    {
        kitAudio = actual;                     // kit nuevo: se callan las voces viejas
        for (auto& v : voces) v.sonido = -1;
    }
    if (kitAudio == nullptr) return;

    int hecho = 0;
    for (const auto meta : midi)
    {
        const auto m = meta.getMessage();
        const int t = juce::jlimit (0, buffer.getNumSamples(), meta.samplePosition);
        if (t > hecho) { render (buffer, *kitAudio, hecho, t - hecho); hecho = t; }
        if (m.isNoteOn())
        {
            const int k = m.getNoteNumber() - 36;
            if (k >= 0 && k < (int) kitAudio->sonidos.size() && kitAudio->sonidos[(size_t) k].audio.getNumSamples() > 1)
            {
                auto& v = voces[(size_t) siguienteVoz];
                siguienteVoz = (siguienteVoz + 1) % (int) voces.size();
                v.sonido = k;
                v.pos = 0;
                // mismo volumen que en la ventana de DrumMirror: ganancia * (vel/127)^(1/0.6)
                v.g = kitAudio->sonidos[(size_t) k].ganancia * std::pow (m.getFloatVelocity(), 1.0f / 0.6f);
            }
        }
        else if (m.isAllNotesOff() || m.isAllSoundOff())
            for (auto& v : voces) v.sonido = -1;
    }
    if (hecho < buffer.getNumSamples()) render (buffer, *kitAudio, hecho, buffer.getNumSamples() - hecho);
}

void DrumMirrorProcessor::getStateInformation (juce::MemoryBlock& dest)
{
    juce::ValueTree v ("DrumMirror");
    v.setProperty ("cancion", cancionActual(), nullptr);
    v.setProperty ("multisalida", multiSalida->get(), nullptr);
    v.setProperty ("escala", escalaVentana, nullptr);
    juce::MemoryOutputStream o (dest, false);
    v.writeToStream (o);
}

void DrumMirrorProcessor::setStateInformation (const void* data, int size)
{
    auto v = juce::ValueTree::readFromData (data, (size_t) size);
    if (! v.isValid()) return;
    *multiSalida = (bool) v.getProperty ("multisalida", false);
    escalaVentana = juce::jlimit (0.5f, 2.0f, (float) v.getProperty ("escala", 1.0f));
    auto c = v.getProperty ("cancion").toString();
    if (c.isNotEmpty()) cargarKit (c);
}

juce::AudioProcessorEditor* DrumMirrorProcessor::createEditor() { return new DrumMirrorEditor (*this); }

juce::AudioProcessor* JUCE_CALLTYPE createPluginFilter() { return new DrumMirrorProcessor(); }
