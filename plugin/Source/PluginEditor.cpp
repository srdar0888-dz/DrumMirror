#include "PluginEditor.h"
#include "ArrastreMac.h"

static const char* kUrl = "http://127.0.0.1:8770";

static bool servidorVivo()
{
    auto op = juce::URL::InputStreamOptions (juce::URL::ParameterHandling::inAddress).withConnectionTimeoutMs (500);
    return juce::URL (juce::String (kUrl) + "/api/estado").createInputStream (op) != nullptr;
}

static void arrancarServidor()
{
    auto app = DrumMirrorProcessor::carpetaApp();
   #if JUCE_WINDOWS
    // Windows: pythonw.exe (sin ventana negra); las carpetas van como argumentos
    auto py = app.getParentDirectory().getChildFile ("python/pythonw.exe");
    juce::StringArray args { py.getFullPathName(), app.getChildFile ("dm_servidor.py").getFullPathName(), "--sin-navegador" };
    if (app.getParentDirectory() == DrumMirrorProcessor::instalacion())
        args.addArray (juce::StringArray { "--datos", DrumMirrorProcessor::carpetaDatos().getFullPathName(),
                                           "--config", DrumMirrorProcessor::carpetaConfig().getFullPathName(),
                                           "--modelos", DrumMirrorProcessor::instalacion().getChildFile ("modelos").getFullPathName() });
    juce::ChildProcess p;
    p.start (args, 0);
    return;
   #endif
    auto py = app.getParentDirectory().getChildFile ("python/bin/python3");            // instalado
    if (! py.existsAsFile()) py = app.getParentDirectory().getChildFile ("venv_onnx/bin/python");   // desarrollo
    juce::String env;
    if (app.getParentDirectory() == DrumMirrorProcessor::instalacion())
    {
        auto datos = DrumMirrorProcessor::carpetaDatos();
        auto config = DrumMirrorProcessor::carpetaConfig();
        env << "DRUMMIRROR_DATOS=" << datos.getFullPathName().quoted() << " DRUMMIRROR_CONFIG=" << config.getFullPathName().quoted()
            << " DRUMMIRROR_MODELOS=" << DrumMirrorProcessor::instalacion().getChildFile ("modelos").getFullPathName().quoted()
            << " PYTHONDONTWRITEBYTECODE=1 ";
    }
    auto cmd = "cd " + app.getFullPathName().quoted() + " && " + env + "nohup " + py.getFullPathName().quoted()
             + " dm_servidor.py --sin-navegador > /dev/null 2>&1 &";
    juce::ChildProcess p;
    p.start (juce::StringArray { "/bin/sh", "-c", cmd }, 0);
    p.waitForProcessToFinish (2000);
}

static juce::File carpetaDescargas()
{
    auto d = juce::File::getSpecialLocation (juce::File::userHomeDirectory).getChildFile ("Downloads");
    return d.isDirectory() ? d : juce::File::getSpecialLocation (juce::File::userDesktopDirectory);
}

static juce::File archivoDeResultado (const juce::var& v)
{
    auto dir = DrumMirrorProcessor::carpetaDatos().getChildFile ("Resultados").getChildFile (v["r"].toString());
    auto f = dir.getChildFile (v["p"].toString());
    return f.isAChildOf (dir) ? f : juce::File();
}

// {nombre, b64} -> archivo en "dir" (si noPisar, no reemplaza uno que ya exista)
static juce::File guardarDatos (const juce::var& v, const juce::File& dir, bool noPisar = false)
{
    auto nombre = juce::File::createLegalFileName (v["nombre"].toString());
    juce::MemoryOutputStream mo;   // base64 normal (el de la página), no el formato propio de MemoryBlock
    if (nombre.isEmpty() || ! juce::Base64::convertFromBase64 (mo, v["b64"].toString()) || mo.getDataSize() == 0) return {};
    auto mb = mo.getMemoryBlock();
    dir.createDirectory();
    auto f = noPisar ? dir.getNonexistentChildFile (nombre.upToLastOccurrenceOf (".", false, false), "." + nombre.fromLastOccurrenceOf (".", false, false), false)
                     : dir.getChildFile (nombre);
    return f.replaceWithData (mb.getData(), mb.getSize()) ? f : juce::File();
}

static juce::File& seleccionLista() { static juce::File f; return f; }

juce::WebBrowserComponent::Options DrumMirrorEditor::opciones()
{
    using O = juce::WebBrowserComponent::Options;
    return O {}
       #if JUCE_WINDOWS
        // Windows: WebView2 (Edge), con su carpeta de datos en %APPDATA%\DrumMirror (Program Files no se puede escribir)
        .withBackend (O::Backend::webview2)
        .withWinWebView2Options (O::WinWebView2 {}.withUserDataFolder (DrumMirrorProcessor::carpetaConfig().getChildFile ("WebView2")))
       #endif
        .withNativeIntegrationEnabled()
        .withKeepPageLoadedWhenBrowserIsHidden()
        // la ventana avisa qué canción está abierta -> ese es el kit que suena
        .withEventListener ("dmKit", [this] (juce::var v)
        {
            auto r = v["r"].toString();
            if (r.isNotEmpty()) proc.cargarKit (r);
        })
        // ARRASTRAR AL DAW: la ventana "arma" el archivo al apretar el mouse (ver ArrastreMac.mm)
        .withEventListener ("dmArmar", [] (juce::var v)
        {
            auto f = archivoDeResultado (v);
            dmArrastreArmar (f.existsAsFile() ? f.getFullPathName() : juce::String());
        })
        .withEventListener ("dmArmarDatos", [] (juce::var v)
        {
            auto f = guardarDatos (v, juce::File::getSpecialLocation (juce::File::tempDirectory).getChildFile ("DrumMirror arrastres"));
            dmArrastreArmar (f.existsAsFile() ? f.getFullPathName() : juce::String());
        })
        .withEventListener ("dmDesarmar", [] (juce::var) { dmArrastreArmar ({}); })
        // Windows: la página avisa cuando el mouse se mueve con el botón apretado -> empieza el arrastre (en Mac lo hace ArrastreMac.mm)
        .withEventListener ("dmIniciarArrastre", [] (juce::var) { dmArrastreIniciar(); })
        // "No acepto" los términos: en la app independiente se cierra sola; en un DAW queda bloqueado
        // (un plugin nunca debe cerrar el DAW: se podría perder el proyecto)
        .withEventListener ("dmNoAcepto", [this] (juce::var)
        {
            if (proc.wrapperType == juce::AudioProcessor::wrapperType_Standalone)
                juce::Timer::callAfterDelay (2500, [] { juce::JUCEApplicationBase::quit(); });
        })
        // menú "Tamaño": 75 %, 100 %, 125 %, 150 % (la ventana también se puede estirar desde la esquina)
        .withEventListener ("dmTamano", [this] (juce::var v)
        {
            auto f = juce::jlimit (0.75f, 1.5f, (float) (double) v["f"]);
            proc.escalaVentana = f;
            setSize (juce::roundToInt (960 * f), juce::roundToInt (640 * f));
        })
        // la selección de la onda: se guarda lista al seleccionar; con ⌘ + arrastrar se suelta en el DAW
        .withEventListener ("dmPrepSel", [] (juce::var v)
        {
            seleccionLista() = guardarDatos (v, juce::File::getSpecialLocation (juce::File::tempDirectory).getChildFile ("DrumMirror arrastres"));
        })
        .withEventListener ("dmArmarSel", [] (juce::var)
        {
            auto f = seleccionLista();
            dmArrastreArmar (f.existsAsFile() ? f.getFullPathName() : juce::String());
        })
        // BOTONES ⬇: dentro del plugin no hay descargas del navegador -> se guarda en Descargas
        .withEventListener ("dmGuardar", [] (juce::var v)
        {
            auto url = v["url"].toString();
            if (! url.startsWith ("/api/")) return;
            juce::Thread::launch ([url]
            {
                juce::StringPairArray cab;
                auto op = juce::URL::InputStreamOptions (juce::URL::ParameterHandling::inAddress)
                              .withConnectionTimeoutMs (5000).withResponseHeaders (&cab);
                if (auto in = juce::URL (juce::String (kUrl) + url).createInputStream (op))
                {
                    juce::MemoryBlock mb;
                    in->readIntoMemoryBlock (mb);
                    auto disp = cab.getValue ("Content-Disposition", {});
                    auto nombre = juce::URL::removeEscapeChars (disp.fromFirstOccurrenceOf ("''", false, false));
                    if (nombre.isEmpty()) nombre = "DrumMirror";
                    auto f = carpetaDescargas().getNonexistentChildFile (juce::File::createLegalFileName (nombre).upToLastOccurrenceOf (".", false, false),
                                                                          "." + nombre.fromLastOccurrenceOf (".", false, false), false);
                    if (f.replaceWithData (mb.getData(), mb.getSize())) f.revealToUser();
                }
            });
        })
        .withEventListener ("dmGuardarDatos", [] (juce::var v)
        {
            auto f = guardarDatos (v, carpetaDescargas(), true);
            if (f.existsAsFile()) f.revealToUser();
        });
}

DrumMirrorEditor::DrumMirrorEditor (DrumMirrorProcessor& p)
    : AudioProcessorEditor (p), proc (p), web (opciones())
{
    addChildComponent (web);
    // Tamaño de plugin compacto (como otros instrumentos de batería). La página se escala sola
    // al ancho de la ventana, así se ve igual pero más chica; al agrandar, mantiene la proporción.
    setResizable (true, true);
    setResizeLimits (720, 480, 1800, 1200);
    if (auto* c = getConstrainer()) c->setFixedAspectRatio (960.0 / 640.0);
    setSize (juce::roundToInt (960 * proc.escalaVentana), juce::roundToInt (640 * proc.escalaVentana));
    juce::Thread::launch ([this, alive = juce::Component::SafePointer<DrumMirrorEditor> (this)]
    {
        bool ok = servidorVivo();
        if (! ok)
        {
            arrancarServidor();
            for (int i = 0; i < 40 && ! ok; ++i)          // hasta ~20 s
            {
                juce::Thread::sleep (500);
                ok = servidorVivo();
            }
        }
        juce::MessageManager::callAsync ([alive, ok]
        {
            if (auto* e = alive.getComponent()) e->estadoServidor = ok ? 1 : -1;
        });
    });
    startTimer (200);
}

DrumMirrorEditor::~DrumMirrorEditor() { stopTimer(); dmArrastreQuitar(); }

void DrumMirrorEditor::timerCallback()
{
    if (cargada || estadoServidor == 0) return;
    stopTimer();
    if (estadoServidor < 0)
    {
        aviso = "No se pudo abrir DrumMirror.\nRevisa que exista la carpeta:\n" + DrumMirrorProcessor::carpetaApp().getFullPathName();
        repaint();
        return;
    }
    cargada = true;
    auto url = juce::String (kUrl) + "/?plugin=1";
    auto c = proc.cancionActual();
    if (c.isNotEmpty()) url << "&r=" << juce::URL::addEscapeChars (c, true);
    if (proc.wrapperType == juce::AudioProcessor::wrapperType_Standalone) url << "&modo=app";
    web.setVisible (true);
    web.goToURL (url);
    if (auto* peer = getPeer()) dmArrastreInstalar (peer->getNativeHandle());
}


void DrumMirrorEditor::paint (juce::Graphics& g)
{
    g.fillAll (juce::Colour (0xff0b0e13));
    g.setColour (juce::Colour (0xff8ec9ff));
    g.setFont (juce::FontOptions (16.0f));
    g.drawFittedText (aviso, getLocalBounds().reduced (40), juce::Justification::centred, 4);
}

void DrumMirrorEditor::resized()
{
    web.setBounds (getLocalBounds());
    proc.escalaVentana = (float) getWidth() / 960.0f;   // también si se estira desde la esquina
}
