CC ?= gcc
CFLAGS ?= -std=c11 -O2 -Wall -Wextra -Werror -fPIC
LDFLAGS ?= -lm

SRCS = nbody_kernel.c pid_adcs.c ccsds_frame.c
OBJS = $(SRCS:.c=.o)

.PHONY: all test clean

all: libspacelab.so test_kernels shm_telem

libspacelab.so: $(OBJS)
	$(CC) -shared -o $@ $(OBJS) $(LDFLAGS)

%.o: %.c spacelab_kernels.h
	$(CC) $(CFLAGS) -c $< -o $@

test_kernels: test_kernels.c $(OBJS) spacelab_kernels.h
	$(CC) $(CFLAGS) -o $@ test_kernels.c $(OBJS) $(LDFLAGS)

shm_telem: shm_telem.c
	$(CC) $(CFLAGS) -o $@ shm_telem.c $(LDFLAGS)

test: all
	./test_kernels
	./shm_telem

clean:
	rm -f $(OBJS) libspacelab.so test_kernels shm_telem
