cmake_minimum_required(VERSION 3.22.1)

project(tabit-to-gp-native LANGUAGES CXX)

include(FetchContent)

set(tabit_TBT_PARSER_GIT_TAG "0ea4d5bbe071a009297a8d1dbfd3aba07ef92ef3" CACHE STRING "Pinned bostick/tbt-parser commit")

set(TBTPARSER_BUILD_EXE OFF CACHE BOOL "Build upstream tbt-parser executables" FORCE)
set(TBTPARSER_BUILD_TESTS OFF CACHE BOOL "Build upstream tbt-parser tests" FORCE)

FetchContent_Declare(tbt_parser
    GIT_REPOSITORY
        https://github.com/bostick/tbt-parser.git
    GIT_TAG
        ${tabit_TBT_PARSER_GIT_TAG}
)
FetchContent_MakeAvailable(tbt_parser)

add_executable(tabit-to-json
    tabit_to_json.cpp
)

target_link_libraries(tabit-to-json
    PRIVATE
        tbt-parser-lib
        common-lib
        rational-lib
        zlibstatic
)

set_target_properties(tabit-to-json
    PROPERTIES
        CXX_STANDARD 20
        CXX_STANDARD_REQUIRED ON
        CXX_EXTENSIONS NO
)
