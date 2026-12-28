# StarCraft II 4.9.2 with the Python of microdrl, only to read tournament replays of 2019. microdrl stays as it is.
# Building this accepts Blizzard's AI and Machine Learning License. The context is the folder with SC2.4.9.2.zip:
#   docker build --network none --pull=false -t microdrl-4.9.2 -f THIS_FILE runs/pro-replays/game
FROM microdrl AS unpacked
COPY SC2.4.9.2.zip /tmp/game.zip
RUN mkdir /new && bsdtar -xf /tmp/game.zip -C /new --passphrase iagreetotheeula && ls /new/SC2.4.9.2/StarCraftII/Versions

FROM microdrl
RUN rm -rf /root/StarCraftII
COPY --from=unpacked --chmod=755 /new/SC2.4.9.2/StarCraftII /root/StarCraftII
CMD ["python"]
