import domain.model.Bone;
import domain.model.community.MetaEdge;
import domain.model.community.MetaNode;
import domain.service.layout.LayoutService;

import java.lang.reflect.Constructor;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/** Run the same LayoutService used by the normal Kotlin pipeline on one A snapshot. */
public final class GephiForceAtlasRunner {
    public static void main(String[] arguments) throws Exception {
        if (arguments.length != 2) {
            throw new IllegalArgumentException("expected input and output file paths");
        }
        Constructor<MetaNode> nodeConstructor = MetaNode.class.getDeclaredConstructor(
            String.class, double.class, kotlin.jvm.internal.DefaultConstructorMarker.class
        );
        Constructor<MetaEdge> edgeConstructor = MetaEdge.class.getDeclaredConstructor(
            String.class, String.class, String.class, int.class, kotlin.jvm.internal.DefaultConstructorMarker.class
        );
        List<MetaNode> nodes = new ArrayList<>();
        List<MetaEdge> edges = new ArrayList<>();
        for (String line : Files.readAllLines(Path.of(arguments[0]), StandardCharsets.UTF_8)) {
            String[] fields = line.split("\t", -1);
            if (fields.length == 3 && fields[0].equals("node")) {
                nodes.add(nodeConstructor.newInstance(fields[1], Double.parseDouble(fields[2]), null));
            } else if (fields.length == 4 && fields[0].equals("edge")) {
                edges.add(edgeConstructor.newInstance(
                    "structural-" + edges.size(), fields[1], fields[2], Integer.parseInt(fields[3]), null
                ));
            } else {
                throw new IllegalArgumentException("invalid fixture row");
            }
        }
        Bone bone = new Bone(nodes, edges, List.of(), Map.of(), null, Map.of(), Map.of(), Map.of());
        var layout = new LayoutService().generateGlobalLayout(bone);
        List<String> rows = new ArrayList<>();
        for (var entry : layout.getCoordinates().entrySet()) {
            var point = entry.getValue().getCoordinate();
            rows.add(entry.getKey().getValue() + "\t" + point.getX() + "\t" + point.getY());
        }
        Files.write(Path.of(arguments[1]), rows, StandardCharsets.UTF_8);
    }
}
