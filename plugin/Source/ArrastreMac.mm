// Arrastrar archivos desde la ventana del plugin al DAW (macOS).
// La ventana web "arma" el archivo al apretar el mouse; aquí, en el primer movimiento
// con el botón apretado, se empieza el arrastre nativo de macOS con ese evento.
#include "ArrastreMac.h"
#import <AppKit/AppKit.h>
#include <cmath>

@interface DMFuenteArrastre : NSObject <NSDraggingSource>
@end
@implementation DMFuenteArrastre
- (NSDragOperation) draggingSession: (NSDraggingSession*) s sourceOperationMaskForDraggingContext: (NSDraggingContext) c
{
    juce::ignoreUnused (s, c);
    return NSDragOperationCopy;
}
@end

namespace
{
    id monitor = nil;
    NSView* vista = nil;
    NSString* pendiente = nil;
    NSPoint inicio {};
    DMFuenteArrastre* fuente = nil;
    void ponerPendiente (NSString* s) { [s retain]; [pendiente release]; pendiente = s; }   // sin ARC: se retiene a mano
}

void dmArrastreInstalar (void* nsView)
{
    vista = (__bridge NSView*) nsView;
    if (fuente == nil) fuente = [[DMFuenteArrastre alloc] init];
    if (monitor != nil) return;
    monitor = [[NSEvent addLocalMonitorForEventsMatchingMask: NSEventMaskLeftMouseDown | NSEventMaskLeftMouseDragged | NSEventMaskLeftMouseUp
                                                    handler: ^NSEvent* (NSEvent* e)
    {
        if (e.type == NSEventTypeLeftMouseDown) { inicio = e.locationInWindow; ponerPendiente (nil); return e; }   // cada clic empieza sin nada armado
        if (e.type == NSEventTypeLeftMouseUp)   { ponerPendiente (nil); return e; }
        if (pendiente == nil || vista == nil || e.window != vista.window) return e;
        auto p = e.locationInWindow;
        if (std::hypot (p.x - inicio.x, p.y - inicio.y) < 4.0) return e;
        auto url = [NSURL fileURLWithPath: pendiente];
        ponerPendiente (nil);
        auto item = [[[NSDraggingItem alloc] initWithPasteboardWriter: url] autorelease];
        auto r = [vista convertRect: NSMakeRect (p.x - 16, p.y - 16, 32, 32) fromView: nil];
        [item setDraggingFrame: r contents: [[NSWorkspace sharedWorkspace] iconForFile: url.path]];
        [vista beginDraggingSessionWithItems: @[ item ] event: e source: fuente];
        return nil;   // el arrastre ya es nuestro: la página no lo recibe
    }] retain];
}

void dmArrastreQuitar()
{
    if (monitor != nil) { [NSEvent removeMonitor: monitor]; [monitor release]; }
    monitor = nil;
    vista = nil;
    ponerPendiente (nil);
}

void dmArrastreArmar (const juce::String& ruta)   { ponerPendiente (ruta.isEmpty() ? nil : [NSString stringWithUTF8String: ruta.toRawUTF8()]); }

void dmArrastreIniciar() {}   // en Mac el arrastre lo empieza el monitor de eventos de arriba
