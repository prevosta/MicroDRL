# Same Python libraries as the aiarena ladder, plus headless StarCraft II 4.10.
# Building this accepts Blizzard's AI and Machine Learning License.
FROM aiarena/arenaclient-sc2-base:4.10-bookworm AS sc2

FROM aiarena/arenaclient-bot-base:v0.9.0
COPY --from=sc2 /root/StarCraftII /root/StarCraftII
# Software rendering for clip.py. The image above lacks the game's shaders, the first file of Blizzard's own package.
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl libarchive-tools libegl1 libegl-mesa0 libgl1-mesa-dri \
    && rm -rf /var/lib/apt/lists/* \
    && ln -s libEGL.so.1 /usr/lib/x86_64-linux-gnu/libEGL.so
RUN shaders=StarCraftII/Versions/Shaders41359/OpenGL2/baselineCache.bin; \
    curl -fsS -r 0-59999999 http://blzdistsc2-a.akamaihd.net/Linux/SC2.4.10.zip \
    | bsdtar -xqf - -C /root --passphrase iagreetotheeula $shaders; \
    python -c "import sys, zlib; sys.exit(zlib.crc32(open(sys.argv[1], 'rb').read()) != 0xdd9fe510)" /root/$shaders
RUN pip install --no-cache-dir pytest==8.3.4
COPY maps/ /root/StarCraftII/Maps/
ENV SC2PATH=/root/StarCraftII
WORKDIR /app
ENTRYPOINT []
CMD ["python", "train.py", "--help"]
