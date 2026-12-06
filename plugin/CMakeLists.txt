cmake_minimum_required(VERSION 3.22)
project(DrumMirrorPlugin VERSION 0.1.0)

set(CMAKE_OSX_DEPLOYMENT_TARGET "11.0" CACHE STRING "")
# JUCE 9 (AGPLv3) en ../_libs/JUCE (ver .github/workflows/windows.yml)
add_subdirectory(../_libs/JUCE JUCE)

# Mac: VST3 + AU + app. Windows: VST3 + app (Audio Unit es solo de Mac)
if(APPLE)
    set(DM_FORMATOS VST3 AU Standalone)
    set(DM_ARRASTRE Source/ArrastreMac.mm)
else()
    set(DM_FORMATOS VST3 Standalone)
    set(DM_ARRASTRE Source/ArrastreWin.cpp)
endif()

juce_add_plugin(DrumMirror
    COMPANY_NAME "DrumMirror"
    BUNDLE_ID "com.drummirror.plugin"
    IS_SYNTH TRUE
    NEEDS_MIDI_INPUT TRUE
    NEEDS_MIDI_OUTPUT FALSE
    IS_MIDI_EFFECT FALSE
    EDITOR_WANTS_KEYBOARD_FOCUS TRUE
    COPY_PLUGIN_AFTER_BUILD FALSE   # ahora se instala con el .pkg (evita tener dos copias)
    PLUGIN_MANUFACTURER_CODE Drmr
    PLUGIN_CODE Dmr1
    FORMATS ${DM_FORMATOS}
    PRODUCT_NAME "DrumMirror"
    VST3_CATEGORIES Instrument Drum
    AU_MAIN_TYPE kAudioUnitType_MusicDevice
    NEEDS_WEB_BROWSER TRUE
    NEEDS_WEBVIEW2 TRUE)

target_sources(DrumMirror PRIVATE Source/PluginProcessor.cpp Source/PluginEditor.cpp ${DM_ARRASTRE})

target_compile_definitions(DrumMirror PUBLIC
    JUCE_WEB_BROWSER=1
    JUCE_USE_CURL=0
    JUCE_VST3_CAN_REPLACE_VST2=0
    JUCE_DISPLAY_SPLASH_SCREEN=0
    JUCE_USE_WIN_WEBVIEW2_WITH_STATIC_LINKING=1)

target_link_libraries(DrumMirror
    PRIVATE juce::juce_audio_utils juce::juce_gui_extra
    PUBLIC juce::juce_recommended_config_flags juce::juce_recommended_lto_flags juce::juce_recommended_warning_flags)

