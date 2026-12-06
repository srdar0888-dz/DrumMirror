// Arrastrar archivos desde la ventana del plugin al DAW (Windows).
// La página "arma" el archivo al apretar el mouse y avisa (dmIniciarArrastre) cuando el mouse se mueve
// con el botón apretado: ahí empieza el arrastre de Windows (DoDragDrop), que sigue mientras el botón esté apretado.
#include "ArrastreMac.h"
#include <juce_gui_basics/juce_gui_basics.h>

static juce::String& pendiente() { static juce::String s; return s; }

void dmArrastreInstalar (void*) {}
void dmArrastreQuitar()                          { pendiente().clear(); }
void dmArrastreArmar (const juce::String& ruta)  { pendiente() = ruta; }

void dmArrastreIniciar()
{
    auto ruta = pendiente();
    pendiente().clear();
    if (ruta.isNotEmpty() && juce::File (ruta).existsAsFile()
        && juce::ModifierKeys::getCurrentModifiersRealtime().isLeftButtonDown())
        juce::DragAndDropContainer::performExternalDragDropOfFiles ({ ruta }, false);
}
