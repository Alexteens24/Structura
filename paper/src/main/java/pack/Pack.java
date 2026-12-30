package pack;

import com.google.gson.JsonParser;
import org.bukkit.configuration.InvalidConfigurationException;
import org.bukkit.configuration.file.YamlConfiguration;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.zip.*;
import static java.nio.charset.StandardCharsets.UTF_8;

final class Pack {
    private static final String BASE = "data/minecraft/";
    private static final String STRUCT = BASE + "worldgen/structure/";
    private static final String FEATURE = BASE + "worldgen/placed_feature/";
    private static final String TAG = BASE + "tags/worldgen/structure/";
    private static final String ADVANCEMENT = BASE + "advancement/";
    private final Set<String> enabled = new HashSet<>();

    private static InputStream resource(String name) throws IOException {
        var stream = Pack.class.getResourceAsStream("/" + name);
        if (stream == null) throw new FileNotFoundException(name);
        return stream;
    }

    private Pack(Path config) throws IOException {
        var defaults = new YamlConfiguration();
        var user = new YamlConfiguration();
        try (var reader = new InputStreamReader(resource("config.yml"), UTF_8)) {
            defaults.load(reader);
            if (Files.notExists(config)) {
                try (var input = resource("config.yml")) { Files.copy(input, config); }
            }
            user.load(config.toFile());
        } catch (InvalidConfigurationException e) {
            throw new IOException("Invalid YAML in " + config, e);
        }
        for (String key : user.getKeys(true)) {
            if (!defaults.contains(key) || defaults.isBoolean(key) != user.isBoolean(key)
                    || defaults.isConfigurationSection(key) != user.isConfigurationSection(key))
                throw new IOException("Unknown option or invalid value in config.yml: " + key);
        }
        user.setDefaults(defaults);
        for (String ns : defaults.getKeys(false)) {
            if (!user.getBoolean(ns + ".enabled")) continue;
            for (String id : defaults.getConfigurationSection(ns).getKeys(false)) {
                if (!id.equals("enabled") && user.getBoolean(ns + "." + id)) {
                    enabled.add(ns);
                    enabled.add(ns + "." + id);
                }
            }
        }
    }

    // Let vanilla supply its own definitions where the replacement is disabled.
    private boolean keep(String path) {
        return switch (path) {
            case STRUCT + "monument.json", TAG + "on_ocean_explorer_maps.json" -> enabled.contains("betteroceanmonuments");
            case STRUCT + "stronghold.json", TAG + "eye_of_ender_located.json",
                    ADVANCEMENT + "story/follow_ender_eye.json" -> enabled.contains("betterstrongholds");
            case STRUCT + "fortress.json", ADVANCEMENT + "nether/find_fortress.json" -> enabled.contains("betterfortresses");
            case STRUCT + "jungle_pyramid.json" -> enabled.contains("betterjungletemples");
            case STRUCT + "desert_pyramid.json" -> enabled.contains("betterdeserttemples");
            case STRUCT + "swamp_hut.json" -> enabled.contains("betterwitchhuts.witch_hut");
            case TAG + "cats_spawn_in.json", TAG + "cats_spawn_as_black.json" -> enabled.contains("betterwitchhuts");
            case STRUCT + "mineshaft_mesa.json" -> enabled.contains("bettermineshafts.mineshaft_mesa");
            case STRUCT + "mineshaft.json" -> enabled.stream().anyMatch(s ->
                    s.startsWith("bettermineshafts.") && !s.endsWith(".mineshaft_mesa"));
            case TAG + "mineshaft.json" -> enabled.contains("bettermineshafts");
            case FEATURE + "desert_well.json" -> enabled.contains("yungsextras.desert_wells");
            case FEATURE + "monster_room.json", FEATURE + "monster_room_deep.json" -> enabled.contains("betterdungeons.small_dungeon");
            default -> true;
        };
    }

    static Path build(Path folder) throws IOException {
        Files.createDirectories(folder);
        var pack = new Pack(folder.resolve("config.yml"));
        Path target = folder.resolve("generated.zip");
        Path tmp = Files.createTempFile(folder, "pack-", ".tmp");
        try {
            pack.write(tmp);
            return Files.move(tmp, target, StandardCopyOption.REPLACE_EXISTING);
        } finally {
            Files.deleteIfExists(tmp);
        }
    }

    private void write(Path tmp) throws IOException {
        try (var in = new ZipInputStream(resource("mydatapack.zip"));
             var out = new ZipOutputStream(new BufferedOutputStream(Files.newOutputStream(tmp)))) {
            out.setLevel(1);
            for (ZipEntry entry; (entry = in.getNextEntry()) != null;) {
                String path = entry.getName();
                String logical = path.startsWith("modern/") ? path.substring(7) : path;
                if (!keep(logical)) continue;
                out.putNextEntry(new ZipEntry(path));
                String[] parts = logical.split("/");
                // Keep registry IDs available for references and previously generated chunks.
                if (parts.length == 5 && !parts[1].equals("minecraft")
                        && parts[2].equals("worldgen") && parts[3].equals("structure")
                        && !enabled.contains(parts[1] + "." + parts[4].replace(".json", ""))) {
                    var json = JsonParser.parseString(new String(in.readAllBytes(), UTF_8)).getAsJsonObject();
                    json.addProperty("biomes", "#structura:disabled");
                    out.write(json.toString().getBytes(UTF_8));
                } else in.transferTo(out);
                out.closeEntry();
            }
            out.putNextEntry(new ZipEntry("data/structura/tags/worldgen/biome/disabled.json"));
            out.write("{\"replace\":true,\"values\":[]}".getBytes(UTF_8));
            out.closeEntry();
        }
    }
}
