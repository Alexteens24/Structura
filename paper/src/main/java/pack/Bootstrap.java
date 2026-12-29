package pack;

import io.papermc.paper.datapack.Datapack;
import io.papermc.paper.plugin.bootstrap.BootstrapContext;
import io.papermc.paper.plugin.bootstrap.PluginBootstrap;
import io.papermc.paper.plugin.lifecycle.event.types.LifecycleEvents;
import java.io.IOException;
import java.io.UncheckedIOException;

public final class Bootstrap implements PluginBootstrap {
    @Override public void bootstrap(BootstrapContext context) {
        context.getLifecycleManager().registerEventHandler(LifecycleEvents.DATAPACK_DISCOVERY, event -> {
            try {
                var zip = Pack.build(context.getDataDirectory());
                event.registrar().discoverPack(zip, "structures", options -> options
                        .autoEnableOnServerStart(true).position(false, Datapack.Position.TOP));
            } catch (IOException e) {
                throw new UncheckedIOException("Cannot prepare Structura datapack", e);
            }
        });
    }
}
