# oalc's Plasma side: the oalc.plasma QML module (a bridge client and a frame
# item, the Plasma counterpart of waybar-cffi/oalc_waybar.c).
#   make plasma          configure + build into build/plasma
#   make check-plasma    run the QtTest suites (offscreen)
#   make install-plasma  install (PLASMA_PREFIX, DESTDIR)
cmake_minimum_required(VERSION 3.16)
project(oalcplasma LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
find_package(Qt6 6.5 REQUIRED COMPONENTS Core Gui Qml Quick Network Test)
qt_standard_project_setup(REQUIRES 6.5)
set(QT_QML_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR}/qml)

set(OALC_SOURCES
  src/logic.h src/logic.cpp
  src/oalcbridge.h src/oalcbridge.cpp
  src/oalcframe.h src/oalcframe.cpp
)

# One shared library, the plugin plasmashell loads: liboalcplasma.so.
qt_add_qml_module(oalcplasma
  URI oalc.plasma
  VERSION 1.0
  PLUGIN_TARGET oalcplasma
  SOURCES ${OALC_SOURCES}
)
target_compile_options(oalcplasma PRIVATE -Wall -Wextra)
# The generated type registrations include the headers by bare name.
target_include_directories(oalcplasma PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/src)
target_link_libraries(oalcplasma PRIVATE Qt6::Core Qt6::Gui Qt6::Quick Qt6::Network)

set(OALC_QML_DIR lib/qt6/qml/oalc/plasma)
install(TARGETS oalcplasma LIBRARY DESTINATION ${OALC_QML_DIR})
install(DIRECTORY ${CMAKE_BINARY_DIR}/qml/oalc/plasma/
  DESTINATION ${OALC_QML_DIR}
  FILES_MATCHING PATTERN "qmldir" PATTERN "*.qmltypes")

enable_testing()
foreach(name tst_logic tst_bridge tst_frame)
  # The tests compile the sources themselves: a plugin can't be linked against.
  # Plain add_executable: qt_add_executable's finalizer scans for QML imports
  # and trips over the applet's Plasma imports, which the tests don't use.
  add_executable(${name} tests/${name}.cpp ${OALC_SOURCES})
  target_link_libraries(${name} PRIVATE Qt6::Core Qt6::Gui Qt6::Quick Qt6::Network Qt6::Test)
  target_include_directories(${name} PRIVATE src)
  add_test(NAME ${name} COMMAND ${name})
  set_tests_properties(${name} PROPERTIES ENVIRONMENT "QT_QPA_PLATFORM=offscreen")
endforeach()

# The Plasma applet package (metadata, QML, config schema).
install(DIRECTORY package/ DESTINATION share/plasma/plasmoids/oalc.widget)
