package pack;

import java.io.IOException;
import java.nio.file.*;
import java.util.zip.ZipFile;
import static java.nio.charset.StandardCharsets.UTF_8;

public final class Check {
    private static void check(boolean ok, String name) {
        if (!ok) throw new AssertionError(name);
    }

    private static int disabled(ZipFile zip) throws IOException {
        int count = 0;
        for (var entry : zip.stream().filter(e -> e.getName().matches("data/[^/]+/worldgen/structure/.*json")).toList()) {
            try (var stream = zip.getInputStream(entry)) {
                if (new String(stream.readAllBytes(), UTF_8).contains("#structura:disabled")) count++;
            }
        }
        return count;
    }

    public static void main(String[] args) throws Exception {
        Path dir = Files.createTempDirectory("structura-test");
        Path config = dir.resolve("config.yml");
        String map = "data/minecraft/tags/worldgen/structure/on_ocean_explorer_maps.json";
        try {
            try (var zip = new ZipFile(Pack.build(dir).toFile())) {
                check(disabled(zip) == 0 && zip.getEntry(map) != null, "defaults");
            }
            String original = Files.readString(config);
            Files.writeString(config, original.replace("enabled: true", "enabled: false"));
            try (var zip = new ZipFile(Pack.build(dir).toFile())) {
                check(disabled(zip) == 37, "all groups disabled");
                check(zip.stream().noneMatch(e -> e.getName().contains("data/minecraft/")), "vanilla fallback");
            }
            Files.writeString(config, "betteroceanmonuments:\n  enabled: false\nbetterdungeons:\n  zombie_dungeon: false\n");
            try (var zip = new ZipFile(Pack.build(dir).toFile())) {
                var modern = zip.getEntry("modern/data/betterdungeons/worldgen/structure/zombie_dungeon.json");
                check(new String(zip.getInputStream(modern).readAllBytes(), UTF_8).contains("#structura:disabled"), "modern toggle");
                check(disabled(zip) == 2 && zip.getEntry(map) == null, "individual and group settings");
            }
            Files.writeString(config, "betterstrongholds:\n  stronghold: false\n"
                    + "betterfortresses:\n  enabled: false\n");
            try (var zip = new ZipFile(Pack.build(dir).toFile())) {
                for (String path : new String[]{
                        "data/minecraft/worldgen/structure/stronghold.json",
                        "data/minecraft/tags/worldgen/structure/eye_of_ender_located.json",
                        "modern/data/minecraft/advancement/story/follow_ender_eye.json",
                        "modern/data/minecraft/worldgen/structure/fortress.json",
                        "data/minecraft/advancement/nether/find_fortress.json"}) {
                    check(zip.getEntry(path) == null, "restore vanilla " + path);
                }
                check(disabled(zip) == 2, "only Strongholds and Fortresses disabled");
            }
            Files.writeString(config, "betterdungeons:\n  enabled: maybe\n");
            try {
                Pack.build(dir);
                throw new AssertionError("Bad config accepted");
            } catch (IOException expected) {
                check(expected.getMessage().contains("betterdungeons.enabled"), "invalid setting");
            }
            System.out.println("Pack checks passed");
        } finally {
            Files.deleteIfExists(config);
            Files.deleteIfExists(dir.resolve("generated.zip"));
            Files.deleteIfExists(dir);
        }
    }
}
