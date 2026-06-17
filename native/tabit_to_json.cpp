#include "tbt-parser.h"

#include "common/status.h"

#include <array>
#include <cstdio>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <map>
#include <string>
#include <type_traits>
#include <variant>
#include <vector>

using enum Status;

namespace {

std::string json_escape(const std::string &value) {
    std::string escaped;
    for (const auto ch : value) {
        const auto byte = static_cast<unsigned char>(ch);
        switch (ch) {
        case '"':
            escaped += "\\\"";
            break;
        case '\\':
            escaped += "\\\\";
            break;
        case '\b':
            escaped += "\\b";
            break;
        case '\f':
            escaped += "\\f";
            break;
        case '\n':
            escaped += "\\n";
            break;
        case '\r':
            escaped += "\\r";
            break;
        case '\t':
            escaped += "\\t";
            break;
        default:
            if (byte < 0x20 || byte >= 0x80) {
                char escape[7];
                std::snprintf(escape, sizeof(escape), "\\u%04x", byte);
                escaped += escape;
            } else {
                escaped += ch;
            }
        }
    }
    return escaped;
}

std::string decode_pascal_string(const std::vector<char> &raw) {
    if (raw.size() >= 2) {
        auto length = static_cast<std::size_t>(static_cast<unsigned char>(raw[0])) |
            (static_cast<std::size_t>(static_cast<unsigned char>(raw[1])) << 8U);
        if (length == raw.size() - 2U) {
            return std::string(raw.begin() + 2, raw.end());
        }
    }
    if (!raw.empty()) {
        auto length = static_cast<std::size_t>(static_cast<unsigned char>(raw[0]));
        if (length == raw.size() - 1U) {
            return std::string(raw.begin() + 1, raw.end());
        }
    }
    return std::string(raw.begin(), raw.end());
}

void write_string_field(std::ostream &out, const char *name, const std::string &value, bool &first) {
    if (!first) {
        out << ',';
    }
    first = false;
    out << '"' << name << "\":\"" << json_escape(value) << '"';
}

template <typename T>
void write_number_field(std::ostream &out, const char *name, T value, bool &first) {
    if (!first) {
        out << ',';
    }
    first = false;
    out << '"' << name << "\":" << static_cast<long long>(value);
}

template <typename T, std::size_t N>
void write_array(std::ostream &out, const std::array<T, N> &values) {
    out << '[';
    for (std::size_t index = 0; index < values.size(); ++index) {
        if (index != 0U) {
            out << ',';
        }
        out << static_cast<int>(values[index]);
    }
    out << ']';
}

template <typename TrackMetadata>
void write_track_metadata(std::ostream &out, const TrackMetadata &track) {
    bool first = true;
    out << '{';
    if constexpr (requires { track.spaceCount; }) {
        write_number_field(out, "spaceCount", track.spaceCount, first);
    }
    write_number_field(out, "stringCount", track.stringCount, first);
    write_number_field(out, "cleanGuitar", track.cleanGuitar, first);
    write_number_field(out, "mutedGuitar", track.mutedGuitar, first);
    write_number_field(out, "volume", track.volume, first);
    if constexpr (requires { track.modulation; }) {
        write_number_field(out, "modulation", track.modulation, first);
    }
    if constexpr (requires { track.pitchBend; }) {
        write_number_field(out, "pitchBend", track.pitchBend, first);
    }
    if constexpr (requires { track.transposeHalfSteps; }) {
        write_number_field(out, "transposeHalfSteps", track.transposeHalfSteps, first);
    }
    if constexpr (requires { track.midiBank; }) {
        write_number_field(out, "midiBank", track.midiBank, first);
    }
    if constexpr (requires { track.reverb; }) {
        write_number_field(out, "reverb", track.reverb, first);
    }
    if constexpr (requires { track.chorus; }) {
        write_number_field(out, "chorus", track.chorus, first);
    }
    if constexpr (requires { track.pan; }) {
        write_number_field(out, "pan", track.pan, first);
    }
    if constexpr (requires { track.highestNote; }) {
        write_number_field(out, "highestNote", track.highestNote, first);
    }
    if constexpr (requires { track.displayMIDINoteNumbers; }) {
        write_number_field(out, "displayMIDINoteNumbers", track.displayMIDINoteNumbers, first);
    }
    if constexpr (requires { track.midiChannel; }) {
        write_number_field(out, "midiChannel", track.midiChannel, first);
    }
    write_number_field(out, "topLineText", track.topLineText, first);
    write_number_field(out, "bottomLineText", track.bottomLineText, first);
    if (!first) {
        out << ',';
    }
    first = false;
    out << "\"tuningDeltas\":";
    write_array(out, track.tuning);
    write_number_field(out, "drums", track.drums, first);
    out << '}';
}

template <typename Metadata>
void write_metadata(std::ostream &out, const Metadata &metadata) {
    bool first = true;
    out << '{';
    write_string_field(out, "title", decode_pascal_string(metadata.title), first);
    write_string_field(out, "artist", decode_pascal_string(metadata.artist), first);
    if constexpr (requires { metadata.album; }) {
        write_string_field(out, "album", decode_pascal_string(metadata.album), first);
    }
    if constexpr (requires { metadata.transcribedBy; }) {
        write_string_field(out, "transcribedBy", decode_pascal_string(metadata.transcribedBy), first);
    }
    write_string_field(out, "comment", decode_pascal_string(metadata.comment), first);
    out << ",\"tracks\":[";
    for (std::size_t index = 0; index < metadata.tracks.size(); ++index) {
        if (index != 0U) {
            out << ',';
        }
        write_track_metadata(out, metadata.tracks[index]);
    }
    out << "]}";
}

template <typename MapValue>
void write_array_map(std::ostream &out, const std::map<uint16_t, MapValue> &values) {
    out << '[';
    bool first = true;
    for (const auto &[space, bytes] : values) {
        if (!first) {
            out << ',';
        }
        first = false;
        out << "{\"space\":" << space << ",\"values\":";
        write_array(out, bytes);
        out << '}';
    }
    out << ']';
}

void write_effect_changes(std::ostream &out, const std::map<uint16_t, std::map<tbt_track_effect, uint16_t>> &changes) {
    out << '[';
    bool first_space = true;
    for (const auto &[space, effects] : changes) {
        if (!first_space) {
            out << ',';
        }
        first_space = false;
        out << "{\"space\":" << space << ",\"effects\":[";
        bool first_effect = true;
        for (const auto &[effect, value] : effects) {
            if (!first_effect) {
                out << ',';
            }
            first_effect = false;
            out << "{\"effect\":" << static_cast<int>(effect) << ",\"value\":" << value << '}';
        }
        out << "]}";
    }
    out << ']';
}

template <typename Maps>
void write_track_maps(std::ostream &out, const Maps &maps) {
    out << "{\"notes\":";
    write_array_map(out, maps.notesMap);
    if constexpr (requires { maps.alternateTimeRegionsMap; }) {
        out << ",\"alternateTimeRegions\":";
        write_array_map(out, maps.alternateTimeRegionsMap);
    }
    if constexpr (requires { maps.trackEffectChangesMap; }) {
        out << ",\"trackEffectChanges\":";
        write_effect_changes(out, maps.trackEffectChangesMap);
    }
    out << '}';
}

template <typename Body>
void write_body(std::ostream &out, const Body &body) {
    out << "{\"barLines\":";
    write_array_map(out, body.barLinesMap);
    if constexpr (requires { body.barLinesSpaceCount; }) {
        out << ",\"barLinesSpaceCount\":" << body.barLinesSpaceCount;
    }
    out << ",\"tracks\":[";
    for (std::size_t index = 0; index < body.mapsList.size(); ++index) {
        if (index != 0U) {
            out << ',';
        }
        write_track_maps(out, body.mapsList[index]);
    }
    out << "]}";
}

template <typename Header>
void write_header(std::ostream &out, const Header &header) {
    bool first = true;
    out << '{';
    write_number_field(out, "versionNumber", header.versionNumber, first);
    write_number_field(out, "tempo1", header.tempo1, first);
    write_number_field(out, "trackCount", header.trackCount, first);
    write_number_field(out, "featureBitfield", header.featureBitfield, first);
    if constexpr (requires { header.barCount; }) {
        write_number_field(out, "barCount", header.barCount, first);
    }
    if constexpr (requires { header.spaceCount; }) {
        write_number_field(out, "spaceCount", header.spaceCount, first);
    }
    if constexpr (requires { header.lastNonEmptySpace; }) {
        write_number_field(out, "lastNonEmptySpace", header.lastNonEmptySpace, first);
    }
    if constexpr (requires { header.tempo2; }) {
        write_number_field(out, "tempo2", header.tempo2, first);
    }
    if constexpr (requires { header.compressedMetadataLen; }) {
        write_number_field(out, "compressedMetadataLen", header.compressedMetadataLen, first);
    }
    if constexpr (requires { header.crc32Rest; }) {
        write_number_field(out, "crc32Rest", header.crc32Rest, first);
    }
    if constexpr (requires { header.totalByteCount; }) {
        write_number_field(out, "totalByteCount", header.totalByteCount, first);
    }
    if constexpr (requires { header.crc32Header; }) {
        write_number_field(out, "crc32Header", header.crc32Header, first);
    }
    out << '}';
}

template <typename TbtFile>
void write_file(std::ostream &out, const TbtFile &file, const std::string &path) {
    out << '{';
    out << "\"schemaVersion\":1,";
    out << "\"sourcePath\":\"" << json_escape(path) << "\",";
    out << "\"versionString\":\"" << json_escape(tbtFileVersionString(tbt_file(file))) << "\",";
    out << "\"versionNumber\":" << static_cast<int>(file.header.versionNumber) << ',';
    out << "\"header\":";
    write_header(out, file.header);
    out << ",\"metadata\":";
    write_metadata(out, file.metadata);
    out << ",\"body\":";
    write_body(out, file.body);
    out << "}\n";
}

} // namespace

int main(int argc, const char *argv[]) {
    if (argc != 2) {
        std::cerr << "usage: tabit-to-json INPUT.tbt\n";
        return EXIT_FAILURE;
    }

    tbt_file parsed;
    auto status = parseTbtFile(argv[1], parsed);
    if (status != OK) {
        std::cerr << "failed to parse TabIt file\n";
        return EXIT_FAILURE;
    }

    std::visit(
        [&](const auto &file) {
            write_file(std::cout, file, argv[1]);
        },
        parsed);
    return EXIT_SUCCESS;
}
