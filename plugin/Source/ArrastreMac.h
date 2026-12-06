#pragma once
#include <juce_core/juce_core.h>

// macOS: arrastre nativo de archivos desde la ventana del plugin (ver ArrastreMac.mm)
void dmArrastreInstalar (void* nsView);
void dmArrastreQuitar();
void dmArrastreArmar (const juce::String& ruta);   // "" = nada armado
void dmArrastreIniciar();                          // Windows: empieza el arrastre del archivo armado (en Mac no hace nada)
