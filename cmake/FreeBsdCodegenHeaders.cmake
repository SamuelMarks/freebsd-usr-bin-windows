#[=======================================================================[.rst:
FreeBsdCodegenHeaders
---------------------

Pure-CMake build-time C header generators for FreeBSD ``usr.bin`` and Section 3
libraries.

Replaces all Python C-header generation with CMake + ``auto-win-msvc`` /
``cdd-c-transform`` primitives, with zero ``.c`` or ``.h`` files in the
repository working tree and zero CMake text-replacement calls.

Supports both ``include()`` from ``CMakeLists.txt`` / ``GenerateFreeBsdHeaders.cmake``
and standalone ``cmake -P`` execution:
  ``cmake -DFREEBSD_SRC_DIR=<dir> -DFREEBSD_GENERATED_DIR=<dir> [-DFREEBSD_CODEGEN_ACTION=all] -P cmake/FreeBsdCodegenHeaders.cmake``
#]=======================================================================]

include("${CMAKE_CURRENT_LIST_DIR}/FreeBsdSection3Headers.cmake")

if(NOT COMMAND auto_win_msvc_generate_autoconf_header)
    set(_fbsd_awm_candidates "")
    if(DEFINED AUTO_WIN_MSVC_DIR AND NOT "${AUTO_WIN_MSVC_DIR}" STREQUAL "")
        list(APPEND _fbsd_awm_candidates "${AUTO_WIN_MSVC_DIR}/cmake/AutoWinMsvcTransform.cmake")
    endif()
    if(DEFINED ENV{AUTO_WIN_MSVC_DIR} AND NOT "$ENV{AUTO_WIN_MSVC_DIR}" STREQUAL "")
        list(APPEND _fbsd_awm_candidates "$ENV{AUTO_WIN_MSVC_DIR}/cmake/AutoWinMsvcTransform.cmake")
    endif()
    if(DEFINED auto_win_msvc_SOURCE_DIR AND NOT "${auto_win_msvc_SOURCE_DIR}" STREQUAL "")
        list(APPEND _fbsd_awm_candidates "${auto_win_msvc_SOURCE_DIR}/cmake/AutoWinMsvcTransform.cmake")
    endif()
    if(DEFINED CMAKE_BINARY_DIR AND NOT "${CMAKE_BINARY_DIR}" STREQUAL "")
        list(APPEND _fbsd_awm_candidates "${CMAKE_BINARY_DIR}/_deps/auto_win_msvc-src/cmake/AutoWinMsvcTransform.cmake")
    endif()
    list(APPEND _fbsd_awm_candidates
        "${CMAKE_CURRENT_LIST_DIR}/../../auto-win-msvc/cmake/AutoWinMsvcTransform.cmake"
        "${CMAKE_CURRENT_LIST_DIR}/../auto-win-msvc/cmake/AutoWinMsvcTransform.cmake"
    )
    foreach(_awm_cand IN LISTS _fbsd_awm_candidates)
        if(EXISTS "${_awm_cand}")
            include("${_awm_cand}")
            break()
        endif()
    endforeach()
    unset(_fbsd_awm_candidates)
    unset(_awm_cand)
endif()

# Seed CDD_C_TRANSFORM_EXECUTABLE from ENV, build_cdd_verify, or sibling builds
# when running in script mode (`cmake -P`) where CMAKE_BINARY_DIR is CWD.
if((NOT DEFINED CDD_C_TRANSFORM_EXECUTABLE OR NOT EXISTS "${CDD_C_TRANSFORM_EXECUTABLE}")
   AND DEFINED ENV{CDD_C_TRANSFORM_EXECUTABLE}
   AND EXISTS "$ENV{CDD_C_TRANSFORM_EXECUTABLE}")
    get_filename_component(_cdd_env_real "$ENV{CDD_C_TRANSFORM_EXECUTABLE}" REALPATH)
    set(CDD_C_TRANSFORM_EXECUTABLE "${_cdd_env_real}")
    unset(_cdd_env_real)
endif()
if(CMAKE_SCRIPT_MODE_FILE AND (NOT DEFINED CDD_C_TRANSFORM_EXECUTABLE OR NOT EXISTS "${CDD_C_TRANSFORM_EXECUTABLE}"))
    foreach(_cdd_cand
        "${CMAKE_CURRENT_LIST_DIR}/../build_cdd_verify/cdd-c-transform"
        "${CMAKE_CURRENT_LIST_DIR}/../build_cdd_verify/cdd-c-transform.exe"
        "${CMAKE_CURRENT_LIST_DIR}/../build_unix/_awm_host_cdd_c/build/cdd-c-transform"
        "${CMAKE_CURRENT_LIST_DIR}/../build_dos_full/_awm_host_cdd_c/build/cdd-c-transform"
    )
        if(EXISTS "${_cdd_cand}")
            get_filename_component(_cdd_real "${_cdd_cand}" REALPATH)
            set(CDD_C_TRANSFORM_EXECUTABLE "${_cdd_real}")
            break()
        endif()
    endforeach()
    unset(_cdd_cand)
endif()

set(FREEBSD_CONTRIB_CONFIG_LIBS
    libarchive
    libmagic
    liblzma
    zstd
    bsddialog
    ldns
    pkgconf
    less
)

# -----------------------------------------------------------------------------
# _fbsd_cg_write_if_different(<out_path> <content_var>)
# -----------------------------------------------------------------------------
function(_fbsd_cg_write_if_different _out_path _content_var)
    if(EXISTS "${_out_path}")
        file(READ "${_out_path}" _existing)
        if("${_existing}" STREQUAL "${${_content_var}}")
            return()
        endif()
    endif()
    get_filename_component(_out_dir "${_out_path}" DIRECTORY)
    if(_out_dir)
        file(MAKE_DIRECTORY "${_out_dir}")
    endif()
    file(WRITE "${_out_path}" "${${_content_var}}")
endfunction()

# -----------------------------------------------------------------------------
# _fbsd_cg_copy_if_different(<src_path> <dst_path>)
# -----------------------------------------------------------------------------
function(_fbsd_cg_copy_if_different _src_path _dst_path)
    get_filename_component(_dst_dir "${_dst_path}" DIRECTORY)
    if(_dst_dir)
        file(MAKE_DIRECTORY "${_dst_dir}")
    endif()
    execute_process(
        COMMAND "${CMAKE_COMMAND}" -E copy_if_different "${_src_path}" "${_dst_path}"
        RESULT_VARIABLE _cp_rc
    )
    if(NOT _cp_rc EQUAL 0)
        message(FATAL_ERROR "Failed copying ${_src_path} to ${_dst_path} (${_cp_rc})")
    endif()
endfunction()

# -----------------------------------------------------------------------------
# _fbsd_cg_escape_c_str(<in_str> <out_var>)
#
# Escape backslashes and double quotes for C string literals using string(FIND)
# and string(SUBSTRING).
# -----------------------------------------------------------------------------
function(_fbsd_cg_escape_c_str _in_str _out_var)
    string(ASCII 92 _bs)
    string(ASCII 34 _dq)
    string(FIND "${_in_str}" "${_bs}" _has_bs)
    string(FIND "${_in_str}" "${_dq}" _has_dq)
    if(_has_bs EQUAL -1 AND _has_dq EQUAL -1)
        set(${_out_var} "${_in_str}" PARENT_SCOPE)
        return()
    endif()
    string(LENGTH "${_in_str}" _len)
    set(_res "")
    set(_i 0)
    while(_i LESS _len)
        string(SUBSTRING "${_in_str}" ${_i} 1 _ch)
        if("${_ch}" STREQUAL "${_bs}" OR "${_ch}" STREQUAL "${_dq}")
            string(APPEND _res "${_bs}${_ch}")
        else()
            string(APPEND _res "${_ch}")
        endif()
        math(EXPR _i "${_i} + 1")
    endwhile()
    set(${_out_var} "${_res}" PARENT_SCOPE)
endfunction()

# -----------------------------------------------------------------------------
# _fbsd_cg_sanitize_upper(<in_str> <out_var>)
#
# Convert <in_str> to uppercase and map non-[A-Z0-9_] characters to '_'
# using character-by-character inspection.
# -----------------------------------------------------------------------------
function(_fbsd_cg_sanitize_upper _in_str _out_var)
    string(TOUPPER "${_in_str}" _up)
    string(LENGTH "${_up}" _len)
    set(_res "")
    set(_i 0)
    while(_i LESS _len)
        string(SUBSTRING "${_up}" ${_i} 1 _ch)
        if("${_ch}" MATCHES "^[A-Z0-9_]$")
            string(APPEND _res "${_ch}")
        else()
            string(APPEND _res "_")
        endif()
        math(EXPR _i "${_i} + 1")
    endwhile()
    set(${_out_var} "${_res}" PARENT_SCOPE)
endfunction()

# -----------------------------------------------------------------------------
# freebsd_emit_dos_strdefs_header(
#     OUTPUT     <hdr_path>
#     [PREINCLUDE <preinclude_path>]
#     [DEFS       <KEY=VAL> ...]
# )
#
# Emit OpenWatcom DOS force-included string-macro definition header.
# -----------------------------------------------------------------------------
function(freebsd_emit_dos_strdefs_header)
    cmake_parse_arguments(ARG "" "OUTPUT;PREINCLUDE" "DEFS" ${ARGN})
    if(NOT ARG_OUTPUT)
        message(FATAL_ERROR "freebsd_emit_dos_strdefs_header requires OUTPUT")
    endif()
    string(ASCII 10 _nl)
    string(ASCII 34 _dq)
    set(_txt "")
    foreach(_def IN LISTS ARG_DEFS)
        string(FIND "${_def}" "=" _eq)
        if(_eq GREATER 0)
            string(SUBSTRING "${_def}" 0 ${_eq} _d_key)
            math(EXPR _v_idx "${_eq} + 1")
            string(SUBSTRING "${_def}" ${_v_idx} -1 _d_val)
            string(APPEND _txt "#ifndef ${_d_key}${_nl}#define ${_d_key} ${_d_val}${_nl}#endif${_nl}")
        endif()
    endforeach()
    if(ARG_PREINCLUDE)
        string(APPEND _txt "#include ${_dq}${ARG_PREINCLUDE}${_dq}${_nl}")
    endif()
    _fbsd_cg_write_if_different("${ARG_OUTPUT}" _txt)
endfunction()

# -----------------------------------------------------------------------------
# freebsd_emit_libfetch_errlist_header(
#     ERRORS_PATH    <path>
#     OUTPUT         <path>
#     ARRAY_NAME     <ident>
#     PROTOCOL_LABEL <proto>
# )
#
# Generate ftperr.h or httperr.h from lib/libfetch/*.errors.
# -----------------------------------------------------------------------------
function(freebsd_emit_libfetch_errlist_header)
    cmake_parse_arguments(ARG "" "ERRORS_PATH;OUTPUT;ARRAY_NAME;PROTOCOL_LABEL" "" ${ARGN})
    if(NOT ARG_ERRORS_PATH OR NOT EXISTS "${ARG_ERRORS_PATH}" OR IS_DIRECTORY "${ARG_ERRORS_PATH}")
        message(FATAL_ERROR "libfetch errors table not found: ${ARG_ERRORS_PATH}")
    endif()
    if(NOT ARG_OUTPUT OR NOT ARG_ARRAY_NAME OR NOT ARG_PROTOCOL_LABEL)
        message(FATAL_ERROR "freebsd_emit_libfetch_errlist_header requires OUTPUT, ARRAY_NAME, and PROTOCOL_LABEL")
    endif()

    string(ASCII 10 _nl)
    string(ASCII 34 _dq)
    string(ASCII 9 _tab)
    file(STRINGS "${ARG_ERRORS_PATH}" _raw_lines)
    set(_entries "")
    foreach(_rline IN LISTS _raw_lines)
        string(STRIP "${_rline}" _sline)
        if(NOT "${_sline}" STREQUAL "" AND NOT "${_sline}" MATCHES "^#")
            list(APPEND _entries "${_sline}")
        endif()
    endforeach()
    if(_entries)
        list(SORT _entries)
    endif()

    set(_out "static struct fetcherr ${ARG_ARRAY_NAME}[] = {${_nl}")
    set(_entry_re "^([^ ${_tab}]+)[ ${_tab}]+([^ ${_tab}]+)[ ${_tab}]+(.*)$")
    foreach(_ent IN LISTS _entries)
        if("${_ent}" MATCHES "${_entry_re}")
            set(_num "${CMAKE_MATCH_1}")
            set(_cat "${CMAKE_MATCH_2}")
            set(_msg "${CMAKE_MATCH_3}")
            _fbsd_cg_escape_c_str("${_msg}" _esc_msg)
            string(APPEND _out "    { ${_num}, FETCH_${_cat}, ${_dq}${_esc_msg}${_dq} },${_nl}")
        endif()
    endforeach()
    string(APPEND _out "    { -1, FETCH_UNKNOWN, ${_dq}Unknown ${ARG_PROTOCOL_LABEL} error${_dq} }${_nl}};${_nl}")
    _fbsd_cg_write_if_different("${ARG_OUTPUT}" _out)
endfunction()

# -----------------------------------------------------------------------------
# freebsd_emit_vi_options_def_header(
#     OPTIONS_C_PATH <path>
#     OUTPUT         <path>
# )
#
# Generate options_def.h from contrib/nvi/common/options.c.
# -----------------------------------------------------------------------------
function(freebsd_emit_vi_options_def_header)
    cmake_parse_arguments(ARG "" "OPTIONS_C_PATH;OUTPUT" "" ${ARGN})
    if(NOT ARG_OPTIONS_C_PATH OR NOT EXISTS "${ARG_OPTIONS_C_PATH}" OR IS_DIRECTORY "${ARG_OPTIONS_C_PATH}")
        message(FATAL_ERROR "nvi options.c not found: ${ARG_OPTIONS_C_PATH}")
    endif()
    if(NOT ARG_OUTPUT)
        message(FATAL_ERROR "freebsd_emit_vi_options_def_header requires OUTPUT")
    endif()

    string(ASCII 10 _nl)
    string(ASCII 9 _tab)
    set(_opt_re "^/\\*[ ${_tab}]+(O_[0-9A-Z_]+)")
    file(STRINGS "${ARG_OPTIONS_C_PATH}" _matched_lines REGEX "${_opt_re}")
    set(_out "")
    set(_cnt 0)
    foreach(_ln IN LISTS _matched_lines)
        if("${_ln}" MATCHES "${_opt_re}")
            string(APPEND _out "#define ${CMAKE_MATCH_1} ${_cnt}${_nl}")
            math(EXPR _cnt "${_cnt} + 1")
        endif()
    endforeach()
    string(APPEND _out "#define O_OPTIONCOUNT ${_cnt}${_nl}")
    _fbsd_cg_write_if_different("${ARG_OUTPUT}" _out)
endfunction()

# -----------------------------------------------------------------------------
# freebsd_emit_ncurses_codegen_headers(
#     OUT_DIR    <dir>
#     [CAPS_PATH <path>]
# )
#
# Generate termsort.h, ncurses_cfg.h, ncurses_def.h, and Section 3 curses
# headers (unctrl.h, term.h, termcap.h, curses.h, ncurses.h) into <OUT_DIR>.
# -----------------------------------------------------------------------------
function(freebsd_emit_ncurses_codegen_headers)
    cmake_parse_arguments(ARG "" "OUT_DIR;CAPS_PATH" "" ${ARGN})
    if(NOT ARG_OUT_DIR)
        message(FATAL_ERROR "freebsd_emit_ncurses_codegen_headers requires OUT_DIR")
    endif()
    file(MAKE_DIRECTORY "${ARG_OUT_DIR}")

    string(ASCII 9 _tab)
    set(_bool_cnt 0)
    set(_num_cnt 0)
    set(_str_cnt 0)
    if(ARG_CAPS_PATH AND EXISTS "${ARG_CAPS_PATH}" AND NOT IS_DIRECTORY "${ARG_CAPS_PATH}")
        file(STRINGS "${ARG_CAPS_PATH}" _caps_lines)
        foreach(_raw IN LISTS _caps_lines)
            string(STRIP "${_raw}" _st)
            if(NOT "${_st}" STREQUAL ""
               AND NOT "${_st}" MATCHES "^#"
               AND NOT "${_st}" MATCHES "^capalias"
               AND NOT "${_st}" MATCHES "^infoalias"
               AND NOT "${_st}" MATCHES "^used_by")
                string(REGEX MATCHALL "[^ ${_tab}]+" _cols "${_st}")
                list(LENGTH _cols _ncols)
                if(_ncols GREATER_EQUAL 3)
                    list(GET _cols 2 _ctype)
                    if("${_ctype}" STREQUAL "bool")
                        math(EXPR _bool_cnt "${_bool_cnt} + 1")
                    elseif("${_ctype}" STREQUAL "num")
                        math(EXPR _num_cnt "${_num_cnt} + 1")
                    elseif("${_ctype}" STREQUAL "str")
                        math(EXPR _str_cnt "${_str_cnt} + 1")
                    endif()
                endif()
            endif()
        endforeach()
    endif()

    foreach(_kind IN ITEMS bool num str)
        set(_n "${_${_kind}_cnt}")
        if(_n LESS 1)
            set(_n 1)
        endif()
        set(_idx_list "")
        set(_i 0)
        while(_i LESS _n)
            list(APPEND _idx_list "${_i}")
            math(EXPR _i "${_i} + 1")
        endwhile()
        string(JOIN ", " "_${_kind}_indices" ${_idx_list})
    endforeach()

    string(CONFIGURE [=[/* Automatically generated termsort.h */
#ifndef FBSD_NCURSES_TERMSORT_H_
#define FBSD_NCURSES_TERMSORT_H_
static const int bool_terminfo_sort[] = { @_bool_indices@ };
static const int num_terminfo_sort[] = { @_num_indices@ };
static const int str_terminfo_sort[] = { @_str_indices@ };
static const int bool_variable_sort[] = { @_bool_indices@ };
static const int num_variable_sort[] = { @_num_indices@ };
static const int str_variable_sort[] = { @_str_indices@ };
static const int bool_termcap_sort[] = { @_bool_indices@ };
static const int num_termcap_sort[] = { @_num_indices@ };
static const int str_termcap_sort[] = { @_str_indices@ };
#endif
]=] _termsort_h @ONLY)
    _fbsd_cg_write_if_different("${ARG_OUT_DIR}/termsort.h" _termsort_h)

    set(_cfg_h [=[#ifndef NC_CONFIG_H
#define NC_CONFIG_H
#define PACKAGE "ncurses"
#define NCURSES_VERSION "6.5"
#define HAVE_STDINT_H 1
#define HAVE_INTTYPES_H 1
#define HAVE_LIMITS_H 1
#define HAVE_FCNTL_H 1
#define HAVE_SNPRINTF 1
#define HAVE_VSNPRINTF 1
#define HAVE_STRDUP 1
#define HAVE_STRSTR 1
#define SYSTEM_NAME "freebsd-win"
#endif
]=])
    _fbsd_cg_write_if_different("${ARG_OUT_DIR}/ncurses_cfg.h" _cfg_h)

    set(_def_h [=[#ifndef NCURSES_DEF_H
#define NCURSES_DEF_H 1
#endif
]=])
    _fbsd_cg_write_if_different("${ARG_OUT_DIR}/ncurses_def.h" _def_h)

    freebsd_emit_curses_section3_headers("${ARG_OUT_DIR}")
endfunction()

# -----------------------------------------------------------------------------
# freebsd_emit_elftc_headers(
#     FREEBSD_SRC_DIR <dir>
#     OUT_DIR         <dir>
# )
#
# Generate native-elf-format.h, stage sys/elf*.h, and generate _elftc.h via
# auto_win_msvc_generate_autoconf_header.
# -----------------------------------------------------------------------------
function(freebsd_emit_elftc_headers)
    cmake_parse_arguments(ARG "" "FREEBSD_SRC_DIR;OUT_DIR" "" ${ARGN})
    if(NOT ARG_OUT_DIR)
        message(FATAL_ERROR "freebsd_emit_elftc_headers requires OUT_DIR")
    endif()
    file(MAKE_DIRECTORY "${ARG_OUT_DIR}")

    set(_native_elf_h [=[#ifndef NATIVE_ELF_FORMAT_H_
#define NATIVE_ELF_FORMAT_H_
#define ELFTC_CLASS ELFCLASS64
#define ELFTC_ARCH EM_X86_64
#define ELFTC_BYTEORDER ELFDATA2LSB
#endif
]=])
    _fbsd_cg_write_if_different("${ARG_OUT_DIR}/native-elf-format.h" _native_elf_h)

    if(ARG_FREEBSD_SRC_DIR AND IS_DIRECTORY "${ARG_FREEBSD_SRC_DIR}/sys/sys")
        foreach(_hdr IN ITEMS elf32.h elf64.h elf_common.h elf_generic.h)
            if(EXISTS "${ARG_FREEBSD_SRC_DIR}/sys/sys/${_hdr}")
                _fbsd_cg_copy_if_different(
                    "${ARG_FREEBSD_SRC_DIR}/sys/sys/${_hdr}"
                    "${ARG_OUT_DIR}/sys/${_hdr}"
                )
            endif()
        endforeach()
    endif()

    set(_elftc_in "${ARG_FREEBSD_SRC_DIR}/contrib/elftoolchain/common/_elftc.h")
    if(ARG_FREEBSD_SRC_DIR AND EXISTS "${_elftc_in}")
        set(_elftc_out "${ARG_OUT_DIR}/_elftc.h")
        auto_win_msvc_generate_autoconf_header(
            TEMPLATE "${_elftc_in}"
            OUTPUT "${_elftc_out}"
            UNDEFS "ELFTC_NEED_BYTEORDER_EXTENSIONS"
        )
        file(READ "${_elftc_out}" _elftc_base)
        set(_elftc_tail [=[
#ifndef ELFTC_VCSID
#define ELFTC_VCSID(id)
#endif
#ifndef ELFTC_GETPROGNAME
#define ELFTC_GETPROGNAME() getprogname()
#endif
#ifndef ELFTC_BYTE_ORDER_LITTLE_ENDIAN
#define ELFTC_BYTE_ORDER_LITTLE_ENDIAN 1234
#endif
#ifndef ELFTC_BYTE_ORDER_BIG_ENDIAN
#define ELFTC_BYTE_ORDER_BIG_ENDIAN 4321
#endif
#ifndef ELFTC_BYTE_ORDER
#define ELFTC_BYTE_ORDER ELFTC_BYTE_ORDER_LITTLE_ENDIAN
#endif
#ifndef ELFTC_HAVE_MMAP
#define ELFTC_HAVE_MMAP 0
#endif
#ifndef ELFTC_HAVE_STRMODE
#define ELFTC_HAVE_STRMODE 1
#endif
#ifndef roundup2
#define roundup2(x, y) (((x)+((y)-1))&(~((y)-1)))
#endif
]=])
        set(_elftc_full "${_elftc_base}${_elftc_tail}")
        _fbsd_cg_write_if_different("${_elftc_out}" _elftc_full)
    endif()
endfunction()

# -----------------------------------------------------------------------------
# freebsd_emit_iconv_headers(
#     FREEBSD_SRC_DIR <dir>
#     OUT_DIR         <dir>
# )
#
# Copy Citrus iconv headers from lib/libc/iconv/*.h into <OUT_DIR>.
# -----------------------------------------------------------------------------
function(freebsd_emit_iconv_headers)
    cmake_parse_arguments(ARG "" "FREEBSD_SRC_DIR;OUT_DIR" "" ${ARGN})
    if(NOT ARG_FREEBSD_SRC_DIR OR NOT IS_DIRECTORY "${ARG_FREEBSD_SRC_DIR}/lib/libc/iconv")
        return()
    endif()
    file(GLOB _iconv_hdrs "${ARG_FREEBSD_SRC_DIR}/lib/libc/iconv/*.h")
    if(_iconv_hdrs)
        list(SORT _iconv_hdrs)
        file(MAKE_DIRECTORY "${ARG_OUT_DIR}")
        foreach(_hdr IN LISTS _iconv_hdrs)
            get_filename_component(_hname "${_hdr}" NAME)
            _fbsd_cg_copy_if_different("${_hdr}" "${ARG_OUT_DIR}/${_hname}")
        endforeach()
    endif()
endfunction()

# -----------------------------------------------------------------------------
# freebsd_emit_libmd_headers(
#     FREEBSD_SRC_DIR <dir>
#     OUT_DIR         <dir>
# )
#
# Emit mdX.h preprocessor dispatch header for mdXhl.c drivers and copy
# sys/sys/{md4.h,md5.h} into <OUT_DIR>/sys/.
# -----------------------------------------------------------------------------
function(freebsd_emit_libmd_headers)
    cmake_parse_arguments(ARG "" "FREEBSD_SRC_DIR;OUT_DIR" "" ${ARGN})
    if(NOT ARG_OUT_DIR)
        message(FATAL_ERROR "freebsd_emit_libmd_headers requires OUT_DIR")
    endif()
    if(ARG_FREEBSD_SRC_DIR AND EXISTS "${ARG_FREEBSD_SRC_DIR}/lib/libmd/mdXhl.c")
        file(MAKE_DIRECTORY "${ARG_OUT_DIR}")
        set(_mdx_h [=[#ifndef FBSD_LIBMD_MDX_DISPATCH_H_
#define FBSD_LIBMD_MDX_DISPATCH_H_
#ifdef FBSD_MDX_HEADER
#include FBSD_MDX_HEADER
#endif
#endif
]=])
        _fbsd_cg_write_if_different("${ARG_OUT_DIR}/mdX.h" _mdx_h)
    endif()
    if(ARG_FREEBSD_SRC_DIR AND IS_DIRECTORY "${ARG_FREEBSD_SRC_DIR}/sys/sys")
        foreach(_hname IN ITEMS md4.h md5.h)
            if(EXISTS "${ARG_FREEBSD_SRC_DIR}/sys/sys/${_hname}")
                _fbsd_cg_copy_if_different(
                    "${ARG_FREEBSD_SRC_DIR}/sys/sys/${_hname}"
                    "${ARG_OUT_DIR}/sys/${_hname}"
                )
            endif()
        endforeach()
    endif()
endfunction()

# -----------------------------------------------------------------------------
# freebsd_emit_contrib_config_header(
#     LIB_NAME <name>
#     OUTPUT   <path>
#     [VERSION <ver>]
# )
#
# Emit portable _WIN32 / __DOS__ / POSIX config.h for a contrib library.
# -----------------------------------------------------------------------------
function(freebsd_emit_contrib_config_header)
    cmake_parse_arguments(ARG "" "LIB_NAME;OUTPUT;VERSION" "" ${ARGN})
    if(NOT ARG_LIB_NAME OR NOT "${ARG_LIB_NAME}" IN_LIST FREEBSD_CONTRIB_CONFIG_LIBS)
        message(FATAL_ERROR "Unsupported contrib config.h target: ${ARG_LIB_NAME}")
    endif()
    if(NOT ARG_OUTPUT)
        message(FATAL_ERROR "freebsd_emit_contrib_config_header requires OUTPUT")
    endif()
    set(_ver "15.0.0")
    if(DEFINED ARG_VERSION AND NOT "${ARG_VERSION}" STREQUAL "")
        set(_ver "${ARG_VERSION}")
    endif()
    set(_lib "${ARG_LIB_NAME}")
    _fbsd_cg_sanitize_upper("${_lib}" _guard)

    string(CONFIGURE [=[#ifndef FBSD_@_guard@_CONFIG_H_
#define FBSD_@_guard@_CONFIG_H_
#define PACKAGE "@_lib@"
#define PACKAGE_NAME "@_lib@"
#define PACKAGE_VERSION "@_ver@"
#define PACKAGE_URL "https://www.freebsd.org/"
#define PACKAGE_BUGREPORT "https://www.freebsd.org/"
#define VERSION "@_ver@"
#define HAVE_CTYPE_H 1
#define HAVE_STDARG_H 1
#define HAVE_STDBOOL_H 1
#define HAVE__BOOL 1
#define HAVE_STDINT_H 1
#define HAVE_INTTYPES_H 1
#define HAVE_STDLIB_H 1
#define HAVE_STRING_H 1
#define HAVE_LIMITS_H 1
#define HAVE_LOCALE_H 1
#define HAVE_SIGNAL_H 1
#define HAVE_TIME_H 1
#define HAVE_WCHAR_H 1
#define HAVE_WCTYPE_H 1
#define HAVE_ERRNO_H 1
#define HAVE_FCNTL_H 1
#define HAVE_SYS_STAT_H 1
#define HAVE_SYS_TYPES_H 1
#define HAVE_MEMMOVE 1
#define HAVE_MEMSET 1
#define HAVE_STRERROR 1
#define HAVE_STRRCHR 1
#define HAVE_SNPRINTF 1
#define HAVE_VSNPRINTF 1
#define HAVE_STRLCPY 1
#define HAVE_STRLCAT 1
#define HAVE_STRNDUP 1
#define HAVE_STRCASESTR 1
#define HAVE_ASPRINTF 1
#define HAVE_VASPRINTF 1
#define HAVE_GETLINE 1
#if !defined(_WIN32) && !defined(__DOS__)
#define HAVE_UNISTD_H 1
#define HAVE_PTHREAD_H 1
#define HAVE_DIRENT_H 1
#define HAVE_GRP_H 1
#define HAVE_PWD_H 1
#define HAVE_REGEX_H 1
#define HAVE_SYS_IOCTL_H 1
#define HAVE_SYS_PARAM_H 1
#define HAVE_SYS_TIME_H 1
#define HAVE_SYS_UTSNAME_H 1
#define HAVE_SYS_WAIT_H 1
#define HAVE_UTIME_H 1
#define HAVE_UTIMES 1
#define HAVE_CTIME_R 1
#define HAVE_ASCTIME_R 1
#define HAVE_GMTIME_R 1
#define HAVE_LOCALTIME_R 1
#define HAVE_DPRINTF 1
#define HAVE_PREAD 1
#define HAVE_STRUCT_TIMESPEC 1
#else
#define HAVE_PREAD 1
#define HAVE_UTIMES 1
#define HAVE_STRUCT_TIMESPEC 1
#endif
]=] _cfg @ONLY)

    if("${_lib}" STREQUAL "libarchive")
        string(APPEND _cfg [=[#define __LIBARCHIVE_CONFIG_H_INCLUDED 1
#define HAVE_DECL_SIZE_MAX 1
#define HAVE_DECL_SSIZE_MAX 1
#define HAVE_DECL_UINT32_MAX 1
#define HAVE_DECL_INT32_MAX 1
#define HAVE_DECL_INT32_MIN 1
#define HAVE_DECL_UINT64_MAX 1
#define HAVE_DECL_INT64_MAX 1
#define HAVE_DECL_INT64_MIN 1
#define HAVE_DECL_UINTMAX_MAX 1
#define HAVE_DECL_INTMAX_MAX 1
#define HAVE_DECL_INTMAX_MIN 1
#define HAVE_WCSCPY 1
#define HAVE_WCSLEN 1
#define HAVE_WCSCMP 1
#define HAVE_WMEMCMP 1
#define HAVE_WMEMCPY 1
#define HAVE_WMEMMOVE 1
#define HAVE_ZLIB_H 1
#define HAVE_BZLIB_H 1
#define HAVE_LZMA_H 1
#define HAVE_ZSTD_H 1
#define HAVE_ZSTD_COMPRESSSTREAM 1
#define HAVE_EXPAT_H 1
#define HAVE_BSDXML_H 1
#define HAVE_FNMATCH 1
#define HAVE_FNMATCH_H 1
#if defined(_WIN32)
#define HAVE_WINDOWS_H 1
#define HAVE_BCRYPT_H 1
#define HAVE_IO_H 1
#define HAVE_DIRECT_H 1
#define HAVE_PROCESS_H 1
#define HAVE_WINCRYPT_H 1
#define HAVE__GMTIME64_S 1
#define HAVE__LOCALTIME64_S 1
#define HAVE__MKGMTIME 1
#define HAVE__GET_TIMEZONE 1
#elif defined(__DOS__)
#define HAVE_DIRENT_H 1
#define HAVE_FCHDIR 1
#define HAVE_FCNTL 1
#define HAVE_FORK 1
#define HAVE_GRP_H 1
#define HAVE_PIPE 1
#define HAVE_PWD_H 1
#define HAVE_SYS_WAIT_H 1
#define HAVE_UNISTD_H 1
#else
#define HAVE_CHOWN 1
#define HAVE_CHROOT 1
#define HAVE_FCHDIR 1
#define HAVE_FCHMOD 1
#define HAVE_FCHOWN 1
#define HAVE_FCNTL 1
#define HAVE_FORK 1
#define HAVE_FSEEKO 1
#define HAVE_FSTAT 1
#define HAVE_FTRUNCATE 1
#define HAVE_GETEUID 1
#define HAVE_GETPID 1
#define HAVE_LINK 1
#define HAVE_LSTAT 1
#define HAVE_LUTIMES 1
#define HAVE_MKDIR 1
#define HAVE_MKFIFO 1
#define HAVE_MKNOD 1
#define HAVE_PIPE 1
#define HAVE_READLINK 1
#define HAVE_SELECT 1
#define HAVE_SETENV 1
#define HAVE_STRERROR_R 1
#define HAVE_SYMLINK 1
#define HAVE_TIMEGM 1
#define HAVE_TZSET 1
#define HAVE_UNSETENV 1
#define HAVE_UTIME 1
#define HAVE_UTIMES 1
#define HAVE_VFORK 1
#endif
]=])
    elseif("${_lib}" STREQUAL "liblzma")
        string(APPEND _cfg [=[#define ASSUME_RAM 128
#define HAVE_ENCODERS 1
#define HAVE_DECODERS 1
#define HAVE_ENCODER_LZMA1 1
#define HAVE_ENCODER_LZMA2 1
#define HAVE_ENCODER_DELTA 1
#define HAVE_ENCODER_X86 1
#define HAVE_ENCODER_ARM 1
#define HAVE_ENCODER_ARMTHUMB 1
#define HAVE_ENCODER_ARM64 1
#define HAVE_ENCODER_POWERPC 1
#define HAVE_ENCODER_IA64 1
#define HAVE_ENCODER_SPARC 1
#define HAVE_ENCODER_RISCV 1
#define HAVE_DECODER_LZMA1 1
#define HAVE_DECODER_LZMA2 1
#define HAVE_DECODER_DELTA 1
#define HAVE_DECODER_X86 1
#define HAVE_DECODER_ARM 1
#define HAVE_DECODER_ARMTHUMB 1
#define HAVE_DECODER_ARM64 1
#define HAVE_DECODER_POWERPC 1
#define HAVE_DECODER_IA64 1
#define HAVE_DECODER_SPARC 1
#define HAVE_DECODER_RISCV 1
#define HAVE_MF_HC3 1
#define HAVE_MF_HC4 1
#define HAVE_MF_BT2 1
#define HAVE_MF_BT3 1
#define HAVE_MF_BT4 1
#define HAVE_CHECK_CRC32 1
#define HAVE_CHECK_CRC64 1
#define HAVE_CHECK_SHA256 1
#define HAVE_SHA256_H 1
#define HAVE_SHA256_CTX 1
#define HAVE_SHA256_INIT 1
#ifdef __APPLE__
#undef HAVE_CLOCK_GETTIME
#endif
#if defined(_WIN32)
#define MYTHREAD_VISTA 1
#elif !defined(__DOS__)
#define MYTHREAD_POSIX 1
#endif
]=])
    elseif("${_lib}" STREQUAL "libmagic")
        string(APPEND _cfg [=[#ifndef MAGIC
#define MAGIC "/usr/share/misc/magic"
#endif
]=])
    elseif("${_lib}" STREQUAL "pkgconf")
        string(APPEND _cfg [=[#define PKG_DEFAULT_PATH "/usr/local/libdata/pkgconfig:/usr/libdata/pkgconfig"
#define PERSONALITY_PATH "/usr/local/share/pkgconfig/personality.d"
#define SYSTEM_LIBDIR "/usr/lib"
#define SYSTEM_INCLUDEDIR "/usr/include"
]=])
    endif()

    string(APPEND _cfg "#endif\n")
    _fbsd_cg_write_if_different("${ARG_OUTPUT}" _cfg)
endfunction()

# -----------------------------------------------------------------------------
# freebsd_emit_getaddrinfo_tables_header(
#     SYS_SOCKET_H <path>
#     OUTPUT       <path>
# )
#
# Generate tables.h for usr.bin/getaddrinfo from sys/sys/socket.h.
# -----------------------------------------------------------------------------
function(freebsd_emit_getaddrinfo_tables_header)
    cmake_parse_arguments(ARG "" "SYS_SOCKET_H;OUTPUT" "" ${ARGN})
    if(NOT ARG_SYS_SOCKET_H OR NOT EXISTS "${ARG_SYS_SOCKET_H}" OR IS_DIRECTORY "${ARG_SYS_SOCKET_H}")
        message(FATAL_ERROR "sys/sys/socket.h not found: ${ARG_SYS_SOCKET_H}")
    endif()
    if(NOT ARG_OUTPUT)
        message(FATAL_ERROR "freebsd_emit_getaddrinfo_tables_header requires OUTPUT")
    endif()

    string(ASCII 10 _nl)
    string(ASCII 34 _dq)
    string(ASCII 9 _tab)
    set(_def_re "^[ ${_tab}]*#[ ${_tab}]*define[ ${_tab}]+([A-Z0-9_]+)[ ${_tab}]+([0-9]+)([^A-Za-z0-9_]|$)")
    file(STRINGS "${ARG_SYS_SOCKET_H}" _raw_lines REGEX "^[ ${_tab}]*#[ ${_tab}]*define[ ${_tab}]+[A-Z0-9_]+[ ${_tab}]+[0-9]+")

    set(_afs "")
    set(_socktypes "")
    foreach(_ln IN LISTS _raw_lines)
        if("${_ln}" MATCHES "${_def_re}")
            set(_sym "${CMAKE_MATCH_1}")
            if("${_sym}" MATCHES "^AF_(.+)$" AND NOT "${_sym}" STREQUAL "AF_MAX")
                set(_af "${CMAKE_MATCH_1}")
                if(NOT "${_af}" IN_LIST _afs)
                    list(APPEND _afs "${_af}")
                endif()
            elseif("${_sym}" MATCHES "^SOCK_(.+)$" AND NOT "${_sym}" STREQUAL "SOCK_MAXADDRLEN")
                set(_st "${CMAKE_MATCH_1}")
                if(NOT "${_st}" IN_LIST _socktypes)
                    list(APPEND _socktypes "${_st}")
                endif()
            endif()
        endif()
    endforeach()

    set(_out "/* Generated by cmake/FreeBsdCodegenHeaders.cmake from sys/sys/socket.h */${_nl}")
    string(APPEND _out "static const char *const address_families[] = {${_nl}")
    foreach(_af IN LISTS _afs)
        string(TOLOWER "${_af}" _af_low)
        string(APPEND _out "#ifdef AF_${_af}${_nl}    [AF_${_af}] = ${_dq}${_af_low}${_dq},${_nl}#endif${_nl}")
    endforeach()
    string(APPEND _out "    [0] = ${_dq}unspec${_dq},${_nl}};${_nl}${_nl}static const char *const socket_types[] = {${_nl}")
    foreach(_st IN LISTS _socktypes)
        string(TOLOWER "${_st}" _st_low)
        string(APPEND _out "#ifdef SOCK_${_st}${_nl}    [SOCK_${_st}] = ${_dq}${_st_low}${_dq},${_nl}#endif${_nl}")
    endforeach()
    string(APPEND _out "};${_nl}")
    _fbsd_cg_write_if_different("${ARG_OUTPUT}" _out)
endfunction()

# -----------------------------------------------------------------------------
# freebsd_emit_compile_et_headers(OUT_DIR <dir>)
#
# Emit portable Heimdal getarg.h, roken.h, and parse.h for compile_et.
# -----------------------------------------------------------------------------
function(freebsd_emit_compile_et_headers)
    cmake_parse_arguments(ARG "" "OUT_DIR" "" ${ARGN})
    if(NOT ARG_OUT_DIR)
        message(FATAL_ERROR "freebsd_emit_compile_et_headers requires OUT_DIR")
    endif()
    file(MAKE_DIRECTORY "${ARG_OUT_DIR}")

    set(_getarg_h [=[#ifndef FBSD_COMPILE_ET_GETARG_H_
#define FBSD_COMPILE_ET_GETARG_H_
#include <stdio.h>
#include <string.h>
enum { arg_flag = 1 };
struct getargs {
    const char *long_name;
    char short_name;
    int type;
    void *value;
    const char *help;
};
static __inline void arg_printusage(const struct getargs *args, size_t num_args,
                                    const char *progname, const char *extra) {
    size_t i;
    fprintf(stderr, "Usage: %s [options] %s\n",
            progname ? progname : "compile_et", extra ? extra : "");
    for (i = 0; i < num_args; ++i) {
        if (args[i].long_name)
            fprintf(stderr, "  --%s\n", args[i].long_name);
    }
}
static __inline int getarg(const struct getargs *args, size_t num_args,
                           int argc, char **argv, int *optidx) {
    int idx = (optidx && *optidx > 0) ? *optidx : 1;
    while (idx < argc && argv[idx][0] == '-') {
        size_t i;
        int matched = 0;
        if (strcmp(argv[idx], "--") == 0) { idx++; break; }
        for (i = 0; i < num_args; ++i) {
            if ((args[i].long_name && strncmp(argv[idx], "--", 2) == 0 &&
                 strcmp(argv[idx] + 2, args[i].long_name) == 0) ||
                (args[i].short_name && argv[idx][1] == args[i].short_name &&
                 argv[idx][2] == '\0')) {
                if (args[i].value) *(int *)args[i].value = 1;
                matched = 1;
                break;
            }
        }
        if (!matched) return 1;
        idx++;
    }
    if (optidx) *optidx = idx;
    return 0;
}
#endif
]=])

    set(_roken_h [=[#ifndef FBSD_COMPILE_ET_ROKEN_H_
#define FBSD_COMPILE_ET_ROKEN_H_
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static __inline void print_version(const char *progname) {
    printf("%s (FreeBSD 15.0 com_err)\n", progname ? progname : "compile_et");
}
#endif
]=])

    set(_parse_h [=[#ifndef FBSD_COMPILE_ET_PARSE_H_
#define FBSD_COMPILE_ET_PARSE_H_
#if !defined(YYBYACC) && !defined(YYBISON)
#define yyparse fbsd_et_hide_yyparse
#include "parse.tab.h"
#undef yyparse
#ifdef YYDEBUG
#undef YYDEBUG
#endif
#else
#include "parse.tab.h"
#endif
#endif
]=])

    _fbsd_cg_write_if_different("${ARG_OUT_DIR}/getarg.h" _getarg_h)
    _fbsd_cg_write_if_different("${ARG_OUT_DIR}/roken.h" _roken_h)
    _fbsd_cg_write_if_different("${ARG_OUT_DIR}/parse.h" _parse_h)
endfunction()

# -----------------------------------------------------------------------------
# freebsd_emit_localedef_bootstrap_headers(
#     FREEBSD_SRC_DIR <dir>
#     OUT_DIR         <dir>
# )
#
# Emit _ctype.h and transform usr.bin/localedef/bootstrap/*.h out-of-tree via
# cdd-c-transform --transform-local-includes --rewrite-escaped-relative-includes.
# -----------------------------------------------------------------------------
function(freebsd_emit_localedef_bootstrap_headers)
    cmake_parse_arguments(ARG "" "FREEBSD_SRC_DIR;OUT_DIR" "" ${ARGN})
    if(NOT ARG_OUT_DIR)
        message(FATAL_ERROR "freebsd_emit_localedef_bootstrap_headers requires OUT_DIR")
    endif()
    file(MAKE_DIRECTORY "${ARG_OUT_DIR}")

    set(_ctype_priv_h [=[#ifndef FBSD_LOCALEDEF_UNDERSCORE_CTYPE_H_
#define FBSD_LOCALEDEF_UNDERSCORE_CTYPE_H_
#ifndef __FreeBSD__
typedef int __ct_rune_t;
typedef __ct_rune_t __rune_t;
typedef __ct_rune_t __wint_t;
#endif
#ifdef __APPLE__
int isalnum(int);
int isalpha(int);
int isascii(int);
int isblank(int);
int iscntrl(int);
int isdigit(int);
int isgraph(int);
int islower(int);
int isprint(int);
int ispunct(int);
int isspace(int);
int isupper(int);
int isxdigit(int);
int tolower(int);
int toupper(int);
#endif
#ifdef __isctype
#undef __isctype
#endif
#define _CTYPE_A   0x00000100L
#define _CTYPE_C   0x00000200L
#define _CTYPE_D   0x00000400L
#define _CTYPE_G   0x00000800L
#define _CTYPE_L   0x00001000L
#define _CTYPE_P   0x00002000L
#define _CTYPE_S   0x00004000L
#define _CTYPE_U   0x00008000L
#define _CTYPE_X   0x00010000L
#define _CTYPE_B   0x00020000L
#define _CTYPE_R   0x00040000L
#define _CTYPE_I   0x00080000L
#define _CTYPE_T   0x00100000L
#define _CTYPE_Q   0x00200000L
#define _CTYPE_N   0x00400000L
#define _CTYPE_SW0 0x20000000L
#define _CTYPE_SW1 0x40000000L
#define _CTYPE_SW2 0x80000000L
#define _CTYPE_SW3 0xc0000000L
#define _CTYPE_SWM 0xe0000000L
#define _CTYPE_SWS 30
#endif
]=])
    _fbsd_cg_write_if_different("${ARG_OUT_DIR}/_ctype.h" _ctype_priv_h)

    if(ARG_FREEBSD_SRC_DIR AND IS_DIRECTORY "${ARG_FREEBSD_SRC_DIR}/usr.bin/localedef/bootstrap")
        get_filename_component(_boot_real "${ARG_FREEBSD_SRC_DIR}/usr.bin/localedef/bootstrap" REALPATH)
        get_filename_component(_out_real "${ARG_OUT_DIR}" REALPATH)
        file(GLOB _all_boot_hdrs "${_boot_real}/*.h")
        set(_boot_hdrs "")
        foreach(_bh IN LISTS _all_boot_hdrs)
            get_filename_component(_bh_name "${_bh}" NAME)
            if(NOT "${_bh_name}" STREQUAL "_ctype.h"
               AND NOT "${_bh_name}" STREQUAL "ctype.h"
               AND NOT "${_bh_name}" STREQUAL "limits.h")
                list(APPEND _boot_hdrs "${_bh}")
            endif()
        endforeach()
        if(_boot_hdrs)
            list(SORT _boot_hdrs)
            _auto_win_msvc_resolve_cdd_c_transform(_cdd_bin)
            execute_process(
                COMMAND "${_cdd_bin}"
                    --passes=none
                    --transform-local-includes
                    --rewrite-escaped-relative-includes
                    --root-dir "${_boot_real}"
                    --out-dir "${_out_real}"
                    ${_boot_hdrs}
                RESULT_VARIABLE _ld_rc
            )
            if(NOT _ld_rc EQUAL 0)
                message(FATAL_ERROR "cdd-c-transform failed (${_ld_rc}) on localedef bootstrap headers")
            endif()
            # Re-assert our portable _ctype.h in case an escaped header pulled in upstream _ctype.h
            _fbsd_cg_write_if_different("${_out_real}/_ctype.h" _ctype_priv_h)
        endif()
    endif()
endfunction()

# -----------------------------------------------------------------------------
# freebsd_emit_chpass_header(OUT_DIR <dir>)
# -----------------------------------------------------------------------------
function(freebsd_emit_chpass_header)
    cmake_parse_arguments(ARG "" "OUT_DIR" "" ${ARGN})
    if(NOT ARG_OUT_DIR)
        message(FATAL_ERROR "freebsd_emit_chpass_header requires OUT_DIR")
    endif()
    set(_grp_h [=[#ifndef FBSD_CHPASS_GRP_SHIM_H_
#define FBSD_CHPASS_GRP_SHIM_H_
#if !defined(_WIN32) && !defined(__DOS__) && !defined(__WATCOMC__) && defined(__has_include_next)
#if __has_include_next(<grp.h>)
#include_next <grp.h>
#define _FBSD_CHPASS_NATIVE_GRP_H 1
#endif
#endif
#ifndef _FBSD_CHPASS_NATIVE_GRP_H
#include "posix-pwdgrp.h"
#endif
#if defined(_WIN32) || defined(__DOS__) || defined(__WATCOMC__)
#include <paths.h>
#include <pwd.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
int fbsd_chpass_atot_pw(char *p, long *store);
#undef time_t
#define time_t long
#define atot fbsd_chpass_atot_pw
#endif
#endif
]=])
    _fbsd_cg_write_if_different("${ARG_OUT_DIR}/grp.h" _grp_h)
endfunction()

# -----------------------------------------------------------------------------
# freebsd_emit_vacation_header(OUT_DIR <dir>)
# -----------------------------------------------------------------------------
function(freebsd_emit_vacation_header)
    cmake_parse_arguments(ARG "" "OUT_DIR" "" ${ARGN})
    if(NOT ARG_OUT_DIR)
        message(FATAL_ERROR "freebsd_emit_vacation_header requires OUT_DIR")
    endif()
    set(_sm_os_h [=[#ifndef FBSD_VACATION_SM_OS_H_
#define FBSD_VACATION_SM_OS_H_
#define SM_OS_NAME "freebsd"
#define SM_CONF_SYS_CDEFS_H 1
#define SM_CONF_STDBOOL_H 1
#define SM_CONF_STRL 1
#define SM_CONF_SEM 2
#define SM_CONF_STDDEF_H 1
#endif
]=])
    _fbsd_cg_write_if_different("${ARG_OUT_DIR}/sm_os.h" _sm_os_h)
endfunction()

# -----------------------------------------------------------------------------
# freebsd_emit_netstat_nl_defs_header(
#     NLIST_SYMBOLS_PATH <path>
#     OUTPUT             <path>
# )
#
# Generate nl_defs.h from usr.bin/netstat/nlist_symbols.
# -----------------------------------------------------------------------------
function(freebsd_emit_netstat_nl_defs_header)
    cmake_parse_arguments(ARG "" "NLIST_SYMBOLS_PATH;OUTPUT" "" ${ARGN})
    if(NOT ARG_NLIST_SYMBOLS_PATH OR NOT EXISTS "${ARG_NLIST_SYMBOLS_PATH}" OR IS_DIRECTORY "${ARG_NLIST_SYMBOLS_PATH}")
        message(FATAL_ERROR "nlist_symbols not found: ${ARG_NLIST_SYMBOLS_PATH}")
    endif()
    if(NOT ARG_OUTPUT)
        message(FATAL_ERROR "freebsd_emit_netstat_nl_defs_header requires OUTPUT")
    endif()

    string(ASCII 10 _nl)
    string(ASCII 9 _tab)
    file(STRINGS "${ARG_NLIST_SYMBOLS_PATH}" _raw_lines)
    set(_out "#include <nlist.h>${_nl}extern struct nlist nl[];${_nl}")
    set(_idx 0)
    foreach(_rline IN LISTS _raw_lines)
        string(STRIP "${_rline}" _line)
        if(NOT "${_line}" STREQUAL "" AND NOT "${_line}" MATCHES "^#")
            string(REGEX MATCHALL "[^ ${_tab}]+" _fields "${_line}")
            list(LENGTH _fields _nf)
            if(_nf GREATER_EQUAL 2)
                list(GET _fields 1 _sym)
                string(TOUPPER "${_sym}" _sym_up)
                string(APPEND _out "#define${_tab}N_${_sym_up}${_tab}${_idx}${_nl}")
                math(EXPR _idx "${_idx} + 1")
            endif()
        endif()
    endforeach()
    _fbsd_cg_write_if_different("${ARG_OUTPUT}" _out)
endfunction()

# -----------------------------------------------------------------------------
# freebsd_emit_usr_bin_staged_headers(
#     FREEBSD_SRC_DIR <dir>
#     GENERATED_DIR   <dir>
# )
#
# Emit netstat/nl_defs.h, lex/parse.h, less/defines.h, and ftp/tnftp_config.h.
# -----------------------------------------------------------------------------
function(freebsd_emit_usr_bin_staged_headers)
    cmake_parse_arguments(ARG "" "FREEBSD_SRC_DIR;GENERATED_DIR" "" ${ARGN})
    if(NOT ARG_FREEBSD_SRC_DIR OR NOT ARG_GENERATED_DIR)
        message(FATAL_ERROR "freebsd_emit_usr_bin_staged_headers requires FREEBSD_SRC_DIR and GENERATED_DIR")
    endif()

    if(EXISTS "${ARG_FREEBSD_SRC_DIR}/usr.bin/netstat/nlist_symbols")
        freebsd_emit_netstat_nl_defs_header(
            NLIST_SYMBOLS_PATH "${ARG_FREEBSD_SRC_DIR}/usr.bin/netstat/nlist_symbols"
            OUTPUT "${ARG_GENERATED_DIR}/netstat/nl_defs.h"
        )
    endif()

    if(EXISTS "${ARG_FREEBSD_SRC_DIR}/usr.bin/lex/initparse.h")
        _fbsd_cg_copy_if_different(
            "${ARG_FREEBSD_SRC_DIR}/usr.bin/lex/initparse.h"
            "${ARG_GENERATED_DIR}/lex/parse.h"
        )
    endif()

    if(EXISTS "${ARG_FREEBSD_SRC_DIR}/usr.bin/less/defines.h")
        file(READ "${ARG_FREEBSD_SRC_DIR}/usr.bin/less/defines.h" _less_raw)
        set(_less_tail [=[
#ifdef _WIN32
#undef HAVE_OSPEED
#define HAVE_OSPEED 0
#undef HAVE_FDATASYNC
#define HAVE_FDATASYNC 0
#endif
]=])
        set(_less_full "#include <termios.h>\n${_less_raw}${_less_tail}")
        _fbsd_cg_write_if_different("${ARG_GENERATED_DIR}/less/defines.h" _less_full)
    endif()

    if(EXISTS "${ARG_FREEBSD_SRC_DIR}/usr.bin/ftp/tnftp_config.h")
        file(READ "${ARG_FREEBSD_SRC_DIR}/usr.bin/ftp/tnftp_config.h" _ftp_raw)
        set(_ftp_tail [=[
#if !defined(__FreeBSD__) && !defined(__APPLE__)
#ifdef HAVE_SYS_PARAM_H
#include <sys/param.h>
#endif
#undef BSD4_4
#undef HAVE_STRUCT_SOCKADDR_IN_SIN_LEN
#endif
]=])
        set(_ftp_full "${_ftp_raw}${_ftp_tail}")
        _fbsd_cg_write_if_different("${ARG_GENERATED_DIR}/ftp/tnftp_config.h" _ftp_full)
    endif()
endfunction()

# -----------------------------------------------------------------------------
# freebsd_stage_section3_upstream_headers(
#     FREEBSD_SRC_DIR <dir>
#     CODEGEN_ROOT    <dir>
# )
#
# Stage and transform Section 3 upstream headers out-of-tree via auto-win-msvc
# and cdd-c-transform (regex.h, magic.h, ldns/*.h, fetch.h, dpv.h, libnetbsd,
# libopenbsd, and liblzma).
# -----------------------------------------------------------------------------
function(freebsd_stage_section3_upstream_headers)
    cmake_parse_arguments(ARG "" "FREEBSD_SRC_DIR;CODEGEN_ROOT" "" ${ARGN})
    if(NOT ARG_FREEBSD_SRC_DIR OR NOT ARG_CODEGEN_ROOT)
        message(FATAL_ERROR "freebsd_stage_section3_upstream_headers requires FREEBSD_SRC_DIR and CODEGEN_ROOT")
    endif()

    if(EXISTS "${ARG_FREEBSD_SRC_DIR}/include/regex.h")
        _fbsd_cg_copy_if_different(
            "${ARG_FREEBSD_SRC_DIR}/include/regex.h"
            "${ARG_CODEGEN_ROOT}/libregex/regex.h"
        )
    endif()

    if(EXISTS "${ARG_FREEBSD_SRC_DIR}/contrib/file/src/magic.h.in")
        auto_win_msvc_generate_autoconf_header(
            TEMPLATE "${ARG_FREEBSD_SRC_DIR}/contrib/file/src/magic.h.in"
            OUTPUT "${ARG_CODEGEN_ROOT}/libmagic/magic.h"
            DEFINES "MAGIC_VERSION=545"
        )
    endif()

    set(_ldns_in_dir "${ARG_FREEBSD_SRC_DIR}/contrib/ldns/ldns")
    if(IS_DIRECTORY "${_ldns_in_dir}")
        set(_ldns_out_dir "${ARG_CODEGEN_ROOT}/ldns/ldns")
        file(MAKE_DIRECTORY "${_ldns_out_dir}")
        get_filename_component(_ldns_in_real "${_ldns_in_dir}" REALPATH)
        get_filename_component(_ldns_out_real "${_ldns_out_dir}" REALPATH)

        file(GLOB _ldns_all_hdrs "${_ldns_in_real}/*.h")
        set(_ldns_dll_hdrs "")
        foreach(_lh IN LISTS _ldns_all_hdrs)
            get_filename_component(_lh_name "${_lh}" NAME)
            if(NOT "${_lh_name}" STREQUAL "config.h" AND NOT "${_lh_name}" STREQUAL "common.h")
                list(APPEND _ldns_dll_hdrs "${_lh}")
            endif()
        endforeach()
        if(_ldns_dll_hdrs)
            list(SORT _ldns_dll_hdrs)
            _auto_win_msvc_resolve_cdd_c_transform(_cdd_bin)
            execute_process(
                COMMAND "${_cdd_bin}"
                    --target-msvc=modern
                    --with-auto-win-msvc
                    --passes=msvc_port
                    --dll-export-macro "_FBSD_LDNS_DATA"
                    --dll-exports-guard "fbsd_libldns_EXPORTS"
                    --dll-static-guard "FBSD_LDNS_STATIC"
                    --dll-data-symbols "ldns_signing_algorithms,ldns_error_str,ldns_algorithms,ldns_cert_algorithms,ldns_rr_classes,ldns_rcodes,ldns_opcodes,ldns_edns_flags,ldns_output_format_nocomments,ldns_output_format_onlykeyids,ldns_output_format_default,ldns_output_format_bubblebabble,ldns_rbtree_null_node"
                    --root-dir "${_ldns_in_real}"
                    --out-dir "${_ldns_out_real}"
                    ${_ldns_dll_hdrs}
                RESULT_VARIABLE _ldns_rc
            )
            if(NOT _ldns_rc EQUAL 0)
                message(FATAL_ERROR "cdd-c-transform failed (${_ldns_rc}) on ldns headers")
            endif()
        endif()

        if(EXISTS "${_ldns_in_real}/common.h.in")
            auto_win_msvc_instantiate_gnulib_headers(
                TEMPLATE "${_ldns_in_real}/common.h.in"
                OUTPUT "${_ldns_out_real}/common.h"
                SUBSTS
                    "ldns_build_config_have_ssl=0"
                    "ldns_build_config_have_inttypes_h=1"
                    "ldns_build_config_have_attr_format=0"
                    "ldns_build_config_have_attr_unused=0"
                    "ldns_build_config_have_socklen_t=1"
                    "ldns_build_config_use_dane=0"
                    "ldns_build_config_have_b32_pton=0"
                    "ldns_build_config_have_b32_ntop=0"
                    "ldns_build_config_use_dsa=0"
                    "ldns_build_config_use_ed25519=0"
                    "ldns_build_config_use_ed448=0"
            )
        elseif(EXISTS "${_ldns_in_real}/common.h")
            auto_win_msvc_generate_autoconf_header(
                TEMPLATE "${_ldns_in_real}/common.h"
                OUTPUT "${_ldns_out_real}/common.h"
                DEFINES
                    "LDNS_BUILD_CONFIG_HAVE_SSL=0"
                    "LDNS_BUILD_CONFIG_USE_DANE=0"
                    "LDNS_BUILD_CONFIG_USE_DSA=0"
                    "LDNS_BUILD_CONFIG_USE_ED25519=0"
                    "LDNS_BUILD_CONFIG_USE_ED448=0"
                    "LDNS_BUILD_CONFIG_HAVE_ATTR_FORMAT=0"
                    "LDNS_BUILD_CONFIG_HAVE_ATTR_UNUSED=0"
            )
        endif()

        if(EXISTS "${_ldns_in_real}/config.h")
            auto_win_msvc_generate_autoconf_header(
                TEMPLATE "${_ldns_in_real}/config.h"
                OUTPUT "${_ldns_out_real}/config.h"
                DEFINES "HAVE_RANDOM=1"
                UNDEFS
                    HAVE_SSL
                    USE_DANE
                    USE_DSA
                    USE_ED25519
                    USE_ED448
                    USE_GOST
                    USE_ECDSA
                    HAVE_B64_NTOP
                    HAVE_B64_PTON
                    HAVE_ATTR_FORMAT
                    HAVE_ATTR_UNUSED
                PREPEND_INCLUDES "<stdio.h>" "<unistd.h>"
            )
        endif()
    endif()

    if(EXISTS "${ARG_FREEBSD_SRC_DIR}/lib/libfetch/fetch.h")
        file(MAKE_DIRECTORY "${ARG_CODEGEN_ROOT}/libfetch")
        _auto_win_msvc_resolve_cdd_c_transform(_cdd_bin)
        execute_process(
            COMMAND "${_cdd_bin}"
                --target-msvc=modern
                --with-auto-win-msvc
                --passes=msvc_port
                --dll-export-macro "_FBSD_FETCH_DATA"
                --dll-exports-guard "fbsd_libfetch_EXPORTS"
                --dll-static-guard "FBSD_FETCH_STATIC"
                --dll-data-symbols "fetchAuthMethod,fetchLastErrCode,fetchLastErrString,fetchTimeout,fetchRestartCalls,fetchDebug"
                "${ARG_FREEBSD_SRC_DIR}/lib/libfetch/fetch.h"
                -o "${ARG_CODEGEN_ROOT}/libfetch/fetch.h"
            RESULT_VARIABLE _fetch_rc
        )
        if(NOT _fetch_rc EQUAL 0)
            message(FATAL_ERROR "cdd-c-transform failed (${_fetch_rc}) on fetch.h")
        endif()
    endif()

    if(EXISTS "${ARG_FREEBSD_SRC_DIR}/lib/libdpv/dpv.h")
        file(MAKE_DIRECTORY "${ARG_CODEGEN_ROOT}/libdpv")
        _auto_win_msvc_resolve_cdd_c_transform(_cdd_bin)
        execute_process(
            COMMAND "${_cdd_bin}"
                --target-msvc=modern
                --with-auto-win-msvc
                --passes=msvc_port
                --dll-export-macro "_FBSD_DPV_DATA"
                --dll-exports-guard "fbsd_libdpv_EXPORTS"
                --dll-static-guard "FBSD_DPV_STATIC"
                --dll-data-symbols "dpv_overall_read,dpv_interrupt,dpv_abort"
                "${ARG_FREEBSD_SRC_DIR}/lib/libdpv/dpv.h"
                -o "${ARG_CODEGEN_ROOT}/libdpv/dpv.h"
            RESULT_VARIABLE _dpv_rc
        )
        if(NOT _dpv_rc EQUAL 0)
            message(FATAL_ERROR "cdd-c-transform failed (${_dpv_rc}) on dpv.h")
        endif()
    endif()

    if(IS_DIRECTORY "${ARG_FREEBSD_SRC_DIR}/lib/libnetbsd")
        foreach(_hname IN ITEMS efun.h util.h sha2.h)
            if(EXISTS "${ARG_FREEBSD_SRC_DIR}/lib/libnetbsd/${_hname}")
                _fbsd_cg_copy_if_different(
                    "${ARG_FREEBSD_SRC_DIR}/lib/libnetbsd/${_hname}"
                    "${ARG_CODEGEN_ROOT}/libnetbsd/${_hname}"
                )
            endif()
        endforeach()
    endif()

    if(IS_DIRECTORY "${ARG_FREEBSD_SRC_DIR}/lib/libopenbsd")
        foreach(_hname IN ITEMS imsg.h ohash.h)
            if(EXISTS "${ARG_FREEBSD_SRC_DIR}/lib/libopenbsd/${_hname}")
                _fbsd_cg_copy_if_different(
                    "${ARG_FREEBSD_SRC_DIR}/lib/libopenbsd/${_hname}"
                    "${ARG_CODEGEN_ROOT}/libopenbsd/${_hname}"
                )
            endif()
        endforeach()
    endif()

    set(_lzma_base "${ARG_FREEBSD_SRC_DIR}/contrib/xz/src/liblzma")
    if(IS_DIRECTORY "${_lzma_base}")
        file(MAKE_DIRECTORY "${ARG_CODEGEN_ROOT}/liblzma")
        _auto_win_msvc_resolve_cdd_c_transform(_cdd_bin)
        foreach(_rel_h IN ITEMS common/common.h lz/lz_decoder.h)
            if(EXISTS "${_lzma_base}/${_rel_h}")
                get_filename_component(_lz_name "${_rel_h}" NAME)
                execute_process(
                    COMMAND "${_cdd_bin}"
                        --target-msvc=watcom
                        --passes=macros,c_lowering
                        "${_lzma_base}/${_rel_h}"
                        -o "${ARG_CODEGEN_ROOT}/liblzma/${_lz_name}"
                    RESULT_VARIABLE _lz_rc
                )
                if(NOT _lz_rc EQUAL 0)
                    message(FATAL_ERROR "cdd-c-transform failed (${_lz_rc}) on ${_rel_h}")
                endif()
            endif()
        endforeach()
    endif()
endfunction()

# -----------------------------------------------------------------------------
# freebsd_emit_all_codegen_headers(
#     FREEBSD_SRC_DIR <dir>
#     GENERATED_DIR   <dir>
# )
#
# Run all build-time CMake header generators under <GENERATED_DIR>.
# -----------------------------------------------------------------------------
function(freebsd_emit_all_codegen_headers)
    cmake_parse_arguments(ARG "" "FREEBSD_SRC_DIR;GENERATED_DIR" "" ${ARGN})
    if(NOT ARG_FREEBSD_SRC_DIR OR NOT ARG_GENERATED_DIR)
        message(FATAL_ERROR "freebsd_emit_all_codegen_headers requires FREEBSD_SRC_DIR and GENERATED_DIR")
    endif()

    set(_cg "${ARG_GENERATED_DIR}/codegen")
    file(MAKE_DIRECTORY "${_cg}")

    if(IS_DIRECTORY "${ARG_FREEBSD_SRC_DIR}/lib/libfetch")
        if(EXISTS "${ARG_FREEBSD_SRC_DIR}/lib/libfetch/ftp.errors")
            freebsd_emit_libfetch_errlist_header(
                ERRORS_PATH "${ARG_FREEBSD_SRC_DIR}/lib/libfetch/ftp.errors"
                OUTPUT "${_cg}/libfetch/ftperr.h"
                ARRAY_NAME "ftp_errlist"
                PROTOCOL_LABEL "FTP"
            )
        endif()
        if(EXISTS "${ARG_FREEBSD_SRC_DIR}/lib/libfetch/http.errors")
            freebsd_emit_libfetch_errlist_header(
                ERRORS_PATH "${ARG_FREEBSD_SRC_DIR}/lib/libfetch/http.errors"
                OUTPUT "${_cg}/libfetch/httperr.h"
                ARRAY_NAME "http_errlist"
                PROTOCOL_LABEL "HTTP"
            )
        endif()
    endif()

    set(_nvi_opts "${ARG_FREEBSD_SRC_DIR}/contrib/nvi/common/options.c")
    if(EXISTS "${_nvi_opts}")
        freebsd_emit_vi_options_def_header(
            OPTIONS_C_PATH "${_nvi_opts}"
            OUTPUT "${_cg}/vi/options_def.h"
        )
        set(_vi_src "${ARG_FREEBSD_SRC_DIR}/usr.bin/vi")
        if(EXISTS "${_vi_src}/config.h")
            file(READ "${_vi_src}/config.h" _vi_cfg)
            set(_vi_cfg_full "${_vi_cfg}\n#ifdef __linux__\n#undef HAVE_DIRENT_D_NAMLEN\n#endif\n")
            _fbsd_cg_write_if_different("${_cg}/vi/config.h" _vi_cfg_full)
        endif()
        foreach(_vi_h IN ITEMS pathnames.h extern.h)
            if(EXISTS "${_vi_src}/${_vi_h}")
                _fbsd_cg_copy_if_different("${_vi_src}/${_vi_h}" "${_cg}/vi/${_vi_h}")
            endif()
        endforeach()
    endif()

    set(_caps "${ARG_FREEBSD_SRC_DIR}/contrib/ncurses/include/Caps")
    if(EXISTS "${_caps}")
        freebsd_emit_ncurses_codegen_headers(OUT_DIR "${_cg}/ncurses" CAPS_PATH "${_caps}")
    else()
        freebsd_emit_ncurses_codegen_headers(OUT_DIR "${_cg}/ncurses")
    endif()

    freebsd_emit_elftc_headers(
        FREEBSD_SRC_DIR "${ARG_FREEBSD_SRC_DIR}"
        OUT_DIR "${_cg}/elftoolchain"
    )
    freebsd_emit_iconv_headers(
        FREEBSD_SRC_DIR "${ARG_FREEBSD_SRC_DIR}"
        OUT_DIR "${_cg}/iconv"
    )
    freebsd_emit_libmd_headers(
        FREEBSD_SRC_DIR "${ARG_FREEBSD_SRC_DIR}"
        OUT_DIR "${_cg}/libmd"
    )

    freebsd_emit_libarchive_win32_headers("${_cg}/libarchive")
    freebsd_emit_libdialog_section3_headers("${_cg}/libdialog")
    freebsd_emit_libedit_section3_headers("${_cg}/libedit")
    freebsd_emit_libmp_section3_headers("${_cg}/libmp")
    freebsd_emit_libsys_section3_headers("${_cg}/libsys")

    foreach(_clib IN LISTS FREEBSD_CONTRIB_CONFIG_LIBS)
        freebsd_emit_contrib_config_header(
            LIB_NAME "${_clib}"
            OUTPUT "${_cg}/${_clib}/config.h"
        )
        if("${_clib}" STREQUAL "pkgconf")
            freebsd_emit_contrib_config_header(
                LIB_NAME "pkgconf"
                OUTPUT "${_cg}/pkgconf/libpkgconf/config.h"
            )
        endif()
    endforeach()

    if(EXISTS "${ARG_FREEBSD_SRC_DIR}/sys/sys/socket.h")
        freebsd_emit_getaddrinfo_tables_header(
            SYS_SOCKET_H "${ARG_FREEBSD_SRC_DIR}/sys/sys/socket.h"
            OUTPUT "${_cg}/getaddrinfo/tables.h"
        )
    endif()

    freebsd_emit_compile_et_headers(OUT_DIR "${_cg}/compile_et")
    freebsd_emit_localedef_bootstrap_headers(
        FREEBSD_SRC_DIR "${ARG_FREEBSD_SRC_DIR}"
        OUT_DIR "${_cg}/localedef"
    )
    freebsd_emit_chpass_header(OUT_DIR "${_cg}/chpass")
    freebsd_emit_vacation_header(OUT_DIR "${_cg}/vacation")
    freebsd_stage_section3_upstream_headers(
        FREEBSD_SRC_DIR "${ARG_FREEBSD_SRC_DIR}"
        CODEGEN_ROOT "${_cg}"
    )
    freebsd_emit_usr_bin_staged_headers(
        FREEBSD_SRC_DIR "${ARG_FREEBSD_SRC_DIR}"
        GENERATED_DIR "${ARG_GENERATED_DIR}"
    )
endfunction()

if(CMAKE_SCRIPT_MODE_FILE STREQUAL CMAKE_CURRENT_LIST_FILE)
    set(_act "all")
    if(DEFINED FREEBSD_CODEGEN_ACTION AND NOT "${FREEBSD_CODEGEN_ACTION}" STREQUAL "")
        set(_act "${FREEBSD_CODEGEN_ACTION}")
    endif()

    if("${_act}" STREQUAL "all")
        freebsd_emit_all_codegen_headers(
            FREEBSD_SRC_DIR "${FREEBSD_SRC_DIR}"
            GENERATED_DIR "${FREEBSD_GENERATED_DIR}"
        )
    elseif("${_act}" STREQUAL "libfetch_errlist")
        freebsd_emit_libfetch_errlist_header(
            ERRORS_PATH "${FREEBSD_ERRORS_PATH}"
            OUTPUT "${FREEBSD_OUTPUT}"
            ARRAY_NAME "${FREEBSD_ARRAY_NAME}"
            PROTOCOL_LABEL "${FREEBSD_PROTOCOL_LABEL}"
        )
    elseif("${_act}" STREQUAL "vi_options_def")
        freebsd_emit_vi_options_def_header(
            OPTIONS_C_PATH "${FREEBSD_OPTIONS_C_PATH}"
            OUTPUT "${FREEBSD_OUTPUT}"
        )
    elseif("${_act}" STREQUAL "ncurses")
        freebsd_emit_ncurses_codegen_headers(
            OUT_DIR "${FREEBSD_OUT_DIR}"
            CAPS_PATH "${FREEBSD_CAPS_PATH}"
        )
    elseif("${_act}" STREQUAL "elftc")
        freebsd_emit_elftc_headers(
            FREEBSD_SRC_DIR "${FREEBSD_SRC_DIR}"
            OUT_DIR "${FREEBSD_OUT_DIR}"
        )
    elseif("${_act}" STREQUAL "iconv")
        freebsd_emit_iconv_headers(
            FREEBSD_SRC_DIR "${FREEBSD_SRC_DIR}"
            OUT_DIR "${FREEBSD_OUT_DIR}"
        )
    elseif("${_act}" STREQUAL "libmd")
        freebsd_emit_libmd_headers(
            FREEBSD_SRC_DIR "${FREEBSD_SRC_DIR}"
            OUT_DIR "${FREEBSD_OUT_DIR}"
        )
    elseif("${_act}" STREQUAL "contrib_config")
        freebsd_emit_contrib_config_header(
            LIB_NAME "${FREEBSD_LIB_NAME}"
            OUTPUT "${FREEBSD_OUTPUT}"
            VERSION "${FREEBSD_VERSION}"
        )
    elseif("${_act}" STREQUAL "getaddrinfo_tables")
        freebsd_emit_getaddrinfo_tables_header(
            SYS_SOCKET_H "${FREEBSD_SYS_SOCKET_H}"
            OUTPUT "${FREEBSD_OUTPUT}"
        )
    elseif("${_act}" STREQUAL "compile_et")
        freebsd_emit_compile_et_headers(OUT_DIR "${FREEBSD_OUT_DIR}")
    elseif("${_act}" STREQUAL "localedef")
        freebsd_emit_localedef_bootstrap_headers(
            FREEBSD_SRC_DIR "${FREEBSD_SRC_DIR}"
            OUT_DIR "${FREEBSD_OUT_DIR}"
        )
    elseif("${_act}" STREQUAL "chpass")
        freebsd_emit_chpass_header(OUT_DIR "${FREEBSD_OUT_DIR}")
    elseif("${_act}" STREQUAL "vacation")
        freebsd_emit_vacation_header(OUT_DIR "${FREEBSD_OUT_DIR}")
    elseif("${_act}" STREQUAL "netstat_nl_defs")
        freebsd_emit_netstat_nl_defs_header(
            NLIST_SYMBOLS_PATH "${FREEBSD_NLIST_SYMBOLS_PATH}"
            OUTPUT "${FREEBSD_OUTPUT}"
        )
    elseif("${_act}" STREQUAL "usr_bin_staged")
        freebsd_emit_usr_bin_staged_headers(
            FREEBSD_SRC_DIR "${FREEBSD_SRC_DIR}"
            GENERATED_DIR "${FREEBSD_GENERATED_DIR}"
        )
    elseif("${_act}" STREQUAL "section3_upstream")
        freebsd_stage_section3_upstream_headers(
            FREEBSD_SRC_DIR "${FREEBSD_SRC_DIR}"
            CODEGEN_ROOT "${FREEBSD_CODEGEN_ROOT}"
        )
    elseif("${_act}" STREQUAL "dos_strdefs")
        freebsd_emit_dos_strdefs_header(
            OUTPUT "${FREEBSD_OUTPUT}"
            PREINCLUDE "${FREEBSD_PREINCLUDE}"
            DEFS ${FREEBSD_DEFS}
        )
    elseif("${_act}" STREQUAL "stage_multicall_applet")
        if(NOT DEFINED FREEBSD_APPLET_ID OR "${FREEBSD_APPLET_ID}" STREQUAL ""
           OR NOT DEFINED FREEBSD_OUT_DIR OR "${FREEBSD_OUT_DIR}" STREQUAL ""
           OR NOT DEFINED FREEBSD_SOURCES OR "${FREEBSD_SOURCES}" STREQUAL "")
            message(FATAL_ERROR "stage_multicall_applet requires FREEBSD_APPLET_ID, FREEBSD_OUT_DIR, and FREEBSD_SOURCES")
        endif()
        file(MAKE_DIRECTORY "${FREEBSD_OUT_DIR}")
        _fbsd_cg_sanitize_upper("${FREEBSD_APPLET_ID}" _app_up)
        set(_sym_hdr "#ifndef FBSD_${_app_up}_SYM_PREFIX_H_\n#define FBSD_${_app_up}_SYM_PREFIX_H_\n#endif\n")
        _fbsd_cg_write_if_different("${FREEBSD_OUT_DIR}/${FREEBSD_APPLET_ID}_sym_prefix.h" _sym_hdr)
        _auto_win_msvc_resolve_cdd_c_transform(_cdd_bin)
        set(_root_args "")
        if(DEFINED FREEBSD_ROOT_DIR AND NOT "${FREEBSD_ROOT_DIR}" STREQUAL "")
            list(APPEND _root_args "--root-dir" "${FREEBSD_ROOT_DIR}")
        endif()
        execute_process(
            COMMAND "${_cdd_bin}"
                --target-msvc=iso-c11
                --with-auto-win-msvc
                --rename-main "fbsd_${FREEBSD_APPLET_ID}_main"
                --normalize-main-signature
                --multicall-prefix "fbsd_${FREEBSD_APPLET_ID}_"
                --multicall-rename-statics
                --transform-local-includes
                --rewrite-escaped-relative-includes
                ${_root_args}
                --out-dir "${FREEBSD_OUT_DIR}"
                ${FREEBSD_SOURCES}
            RESULT_VARIABLE _mc_rc
        )
        if(NOT _mc_rc EQUAL 0)
            message(FATAL_ERROR "stage_multicall_applet failed (${_mc_rc}) for ${FREEBSD_APPLET_ID}")
        endif()
    else()
        message(FATAL_ERROR "Unknown FREEBSD_CODEGEN_ACTION: ${_act}")
    endif()
endif()
